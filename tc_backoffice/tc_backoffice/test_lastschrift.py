"""BO-16: Lastschrift über Revolut. Revolut nur als Attrappe, erfundene Kunden (@beispiel.invalid).

Ein Testzugang von Revolut für die Lastschrift fehlt; die Attrappe bildet die Merchant API nach ihrer
Beschreibung nach: Aufträge, Zahlung mit gespeichertem Zahlungsmittel, Erstattung, Streitfälle.
"""

import hashlib
import hmac
import json
import os
import time
from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today

from tc_backoffice import lastschrift as L
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.einrichtung.test_rechnungslauf import firma_fuer_e_rechnung
from tc_backoffice.einrichtung.test_rechte import darf, person
from tc_backoffice.rechnung.test_rechnung import _adresse, _kunde

URL = "https://merchant.beispiel.invalid/api"
SCHLUESSEL = "sk_attrappe"
GEHEIMNIS = "wsk_attrappe"
GEAENDERT = (
	"revolut_aktiv",
	"revolut_lastschrift_aktiv",
	"revolut_merchant_url",
	"mandat_betrag",
	"mandat_link_nach_unterschrift",
	"raven_kanal",
)


class Antwort:
	def __init__(self, status: int, daten=None):
		self.status_code = status
		self._daten = daten
		self.content = json.dumps(daten).encode() if daten is not None else b""
		self.ok = status < 400

	def json(self):
		return self._daten


class Attrappe:
	"""Merchant API von Revolut im Kleinen. Zustände setzen die Hilfen von außen."""

	def __init__(self):
		self.auftraege, self.streitfaelle, self.mittel = {}, {}, {}
		self.aufrufe = []
		self.nummer = 0
		self.ablehnen = None  # HTTP-Status für den nächsten Einzug
		# Tests schreiben fest: Kennungen je Attrappe eindeutig, wie bei Revolut (UUID)
		self.praefix = frappe.generate_hash(length=8)

	def _id(self, art):
		self.nummer += 1
		return f"{art}-{self.praefix}-{self.nummer:04d}"

	def __call__(self, methode, url, json=None, headers=None, timeout=None):
		pfad = url.removeprefix(URL)
		self.aufrufe.append((methode, pfad, json))
		if headers.get("Authorization") != f"Bearer {SCHLUESSEL}" or not headers.get("Revolut-Api-Version"):
			return Antwort(401, {"message": "Unauthorized"})
		teile = pfad.strip("/").split("/")
		if methode == "POST" and pfad == "/orders":
			kennung = self._id("ord")
			kunde = json.get("customer") or {}
			kunde_id = kunde.get("id") or self._id("cus")
			self.auftraege[kennung] = {
				"id": kennung,
				"token": f"tok-{kennung}",
				"state": "pending",
				"amount": json["amount"],
				"currency": json["currency"],
				"customer": {"id": kunde_id},
				"merchant_order_data": json.get("merchant_order_data"),
				"payments": [],
				"refunds": [],
			}
			return Antwort(201, self.auftraege[kennung])
		if teile[0] == "disputes":
			streit = self.streitfaelle.get(teile[1])
			return Antwort(200, streit) if streit else Antwort(404, {"message": "Not found"})
		auftrag = self.auftraege.get(teile[1])
		if not auftrag:
			return Antwort(404, {"message": "Order not found"})
		if methode == "GET":
			return Antwort(200, auftrag)
		if pfad.endswith("/payments"):
			if self.ablehnen:
				status, self.ablehnen = self.ablehnen, None
				return Antwort(status, {"message": "abgelehnt"})
			gespeichert = json["saved_payment_method"]
			mittel = self.mittel.get(gespeichert["id"])
			if gespeichert["initiator"] != "merchant" or not mittel or mittel["kunde"] != auftrag["customer"]["id"]:
				return Antwort(422, {"message": "Invalid payment method"})
			zahlung = {"id": self._id("pay"), "state": "processing", "payment_method": dict(mittel["daten"])}
			auftrag["payments"].append(zahlung)
			auftrag["state"] = "processing"
			return Antwort(201, zahlung)
		if pfad.endswith("/refund"):
			auftrag["refunds"].append(json["amount"])
			return Antwort(201, {"id": self._id("ref"), "amount": json["amount"]})
		return Antwort(405, {"message": "?"})

	# --- Zustände wie bei Revolut ---

	def mandat_erteilen(self, auftrag_id, referenz="TC-REV-0001"):
		"""Kunde hat im Fenster IBAN eingegeben und zugestimmt: Zahlung läuft, Referenz steht fest."""
		auftrag = self.auftraege[auftrag_id]
		auftrag["state"] = "processing"
		auftrag["payments"].append(
			{
				"id": self._id("pay"),
				"state": "processing",
				"payment_method": {
					"type": "sepa_direct_debit",
					"mandate_reference": referenz,
					"debtor_iban_last_four": "2051",
					"debtor_name": "Testträger Lastschrift e. V.",
				},
			}
		)

	def abschliessen(self, auftrag_id):
		auftrag = self.auftraege[auftrag_id]
		auftrag["state"] = "completed"
		zahlung = auftrag["payments"][-1]
		zahlung["state"] = "completed"
		mittel = zahlung["payment_method"]
		if not mittel.get("id"):
			mittel["id"] = self._id("pm")
			self.mittel[mittel["id"]] = {"kunde": auftrag["customer"]["id"], "daten": dict(mittel)}

	def scheitern(self, auftrag_id, grund="insufficient_funds"):
		auftrag = self.auftraege[auftrag_id]
		auftrag["state"] = "failed"
		auftrag["payments"][-1].update({"state": "declined", "decline_reason": grund})

	def streitfall(self, auftrag_id, state="lost") -> str:
		kennung = self._id("dsp")
		self.streitfaelle[kennung] = {"id": kennung, "order_id": auftrag_id, "state": state, "reason": "sepa_refund"}
		return kennung


def meldung(daten: dict, geheimnis: str = GEHEIMNIS, alter_ms: int = 0) -> dict:
	roh = json.dumps(daten, separators=(",", ":")).encode()
	zeit = str(int(time.time() * 1000) - alter_ms)
	signatur = "v1=" + hmac.new(geheimnis.encode(), b"v1." + zeit.encode() + b"." + roh, hashlib.sha256).hexdigest()
	return L.meldung_annehmen(roh, zeit, signatur)


class TestGeld(IntegrationTestCase):
	def test_cent_genau(self):
		self.assertEqual(L.cent("123.45"), 12345)
		self.assertEqual(L.cent(0.1 + 0.2), 30)
		self.assertEqual(L.cent("1.005"), 101)
		self.assertEqual(L.cent(1), 100)

	def test_gebuehr_nach_tarif_grow(self):
		# Tabelle im Plan: 0,6 % höchstens 5 € plus 0,20 €
		e = frappe._dict(lastschrift_gebuehr_prozent=0.6, lastschrift_gebuehr_hoechstens=5, lastschrift_gebuehr_fest=0.2)
		self.assertEqual(L.gebuehr("50", e), Decimal("0.50"))
		self.assertEqual(L.gebuehr("80", e), Decimal("0.68"))
		self.assertEqual(L.gebuehr("133", e), Decimal("1.00"))
		self.assertEqual(L.gebuehr("300", e), Decimal("2.00"))
		self.assertEqual(L.gebuehr("500", e), Decimal("3.20"))
		self.assertEqual(L.gebuehr("833.34", e), Decimal("5.20"))
		self.assertEqual(L.gebuehr("10000", e), Decimal("5.20"))
		self.assertEqual(L.gebuehr("0.83", e), Decimal("0.20"))  # 0,498 Cent → 0 Cent


class TestLastschrift(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.kontakt = firma_fuer_e_rechnung()
		cls.firmenanschrift = _adresse("TC Test Firmensitz", "Company", firma(), is_your_company_address=1)
		frappe.db.commit()

	def setUp(self):
		self.vorher = {f: frappe.db.get_single_value("TC Einstellungen", f) for f in GEAENDERT}
		self.umgebung = patch.dict(
			os.environ, {"TC_REVOLUT_MERCHANT_SCHLUESSEL": SCHLUESSEL, "TC_REVOLUT_MELDUNG_GEHEIMNIS": GEHEIMNIS}
		)
		self.umgebung.start()
		self.attrappe = Attrappe()
		self.netz = patch("tc_backoffice.lastschrift.requests.request", self.attrappe)
		self.netz.start()
		self.alarme = []
		self.raven = patch("tc_backoffice.meldungen.raven_melden", side_effect=lambda t: self.alarme.append(t) or True)
		self.raven.start()
		self.schalter(1)

	def tearDown(self):
		frappe.set_user("Administrator")
		self.raven.stop()
		self.netz.stop()
		self.umgebung.stop()
		# Die Abläufe schreiben fest (commit): Einstellungen für andere Tests zurücksetzen.
		for feld, wert in self.vorher.items():
			frappe.db.set_single_value("TC Einstellungen", feld, wert)
		frappe.db.commit()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def schalter(self, aktiv: int):
		doc = frappe.get_single("TC Einstellungen")
		doc.update(
			{
				"revolut_aktiv": aktiv,
				"revolut_lastschrift_aktiv": aktiv,
				"revolut_merchant_url": URL,
				"mandat_betrag": 1,
				"mandat_link_nach_unterschrift": 1,
			}
		)
		doc.save(ignore_permissions=True)
		frappe.db.commit()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	# --- Hilfen ---

	def kunde(self, kurz: str):
		return _kunde(f"Testträger Lastschrift {kurz} {frappe.generate_hash(length=5)}", email_id=f"ls-{kurz}@example.org")  # reservierte Domain; .invalid lässt Frappe nicht in die Warteschlange

	def mandat_aktiv(self, kunde, referenz="TC-REV-0001") -> str:
		"""Der ganze Weg der Erteilung: Link, Fenster, Meldungen."""
		name = L.link_senden(kunde.name)
		schluessel = frappe.db.get_value("TC Lastschriftmandat", name, "link_schluessel")
		token = L.mandat_auftrag(schluessel)["token"]
		auftrag = frappe.db.get_value("TC Lastschriftmandat", name, "revolut_auftrag")
		self.assertEqual(token, f"tok-{auftrag}")
		self.attrappe.mandat_erteilen(auftrag, referenz)
		self.assertEqual(meldung({"event": "ORDER_PAYMENT_AUTHORISATION_STARTED", "order_id": auftrag})["ergebnis"], "erteilt")
		self.attrappe.abschliessen(auftrag)
		self.assertEqual(meldung({"event": "ORDER_COMPLETED", "order_id": auftrag})["ergebnis"], "aktiv")
		return name

	def rechnung(self, kunde: str, menge=1234, preis=0.20):
		si = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"customer": kunde,
				"company": firma(),
				"posting_date": today(),
				"set_posting_time": 1,
				"currency": "EUR",
				"company_address": self.firmenanschrift,
				"customer_address": frappe.db.get_value("Address", {"address_title": f"{kunde} Rechnung"}, "name"),
				"company_contact_person": self.kontakt,
				"taxes_and_charges": frappe.db.get_value(
					"Sales Taxes and Charges Template", {"company": firma(), "is_default": 1}, "name"
				),
				"items": [{"item_code": "UE-BASIC", "qty": menge, "rate": preis}],
			}
		)
		si.set_missing_values()
		si.set_taxes()
		si.insert(ignore_permissions=True)
		si.submit()
		frappe.db.commit()
		return si

	def ankuendigen(self, rechnung: str, am=None):
		frappe.get_doc(
			{
				"doctype": "Communication",
				"communication_type": "Communication",
				"communication_medium": "Email",
				"sent_or_received": "Sent",
				"subject": f"Rechnung {rechnung}",
				"reference_doctype": "Sales Invoice",
				"reference_name": rechnung,
				"communication_date": f"{am or today()} 08:00:00",
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()

	def einzug(self, rechnung: str):
		return frappe.get_doc("TC Lastschrift", {"rechnung": rechnung})

	# --- Signatur ---

	def test_signatur_falsch_alt_oder_ohne_geheimnis_wird_abgewiesen(self):
		daten = {"event": "ORDER_COMPLETED", "order_id": "ord-0000-9999"}
		self.assertEqual(meldung(daten, geheimnis="falsch")["ergebnis"], "abgewiesen")
		self.assertEqual(meldung(daten, alter_ms=5 * 60 * 1000 + 1000)["ergebnis"], "abgewiesen")
		self.assertEqual(meldung(daten, alter_ms=-(5 * 60 * 1000 + 1000))["ergebnis"], "abgewiesen")
		self.assertEqual(meldung(daten, alter_ms=4 * 60 * 1000)["ergebnis"], "unbekannt")
		with patch.dict(os.environ, {"TC_REVOLUT_MELDUNG_GEHEIMNIS": ""}):
			self.assertEqual(meldung(daten)["ergebnis"], "abgewiesen")
		self.assertFalse(frappe.db.exists("TC Revolut Meldung", {"revolut_auftrag": "ord-0000-9999", "verarbeitet": 1}))

	def test_mehrere_signaturen_und_veraenderter_inhalt(self):
		roh = b'{"event":"ORDER_COMPLETED","order_id":"ord-0000-9998"}'
		zeit = str(int(time.time() * 1000))
		gut = "v1=" + hmac.new(GEHEIMNIS.encode(), b"v1." + zeit.encode() + b"." + roh, hashlib.sha256).hexdigest()
		self.assertTrue(L.signatur_stimmt(roh, zeit, f"v1=00ff,{gut}"))
		self.assertFalse(L.signatur_stimmt(roh.replace(b"9998", b"9997"), zeit, gut))
		self.assertFalse(L.signatur_stimmt(roh, "abc", gut))

	# --- Mandat ---

	def test_mandat_erteilen_bestaetigen_und_aktiv(self):
		k = self.kunde("mandat")
		name = self.mandat_aktiv(k)
		m = frappe.get_doc("TC Lastschriftmandat", name)
		self.assertEqual(m.status, "Aktiv")
		self.assertEqual(m.mandatsreferenz, "TC-REV-0001")
		self.assertEqual(m.iban_endung, "2051")
		self.assertTrue(m.revolut_zahlungsmittel)
		self.assertEqual(m.glaeubiger_id, "DE98ZZZ09999999999")
		self.assertGreaterEqual(getdate(m.aufbewahren_bis), getdate(add_days(today(), 14 * 28)))
		# Bestätigung an den Kunden, Link vorher
		mails = frappe.get_all("Email Queue", filters={"reference_doctype": "TC Lastschriftmandat", "reference_name": name}, pluck="name")
		self.assertEqual(len(mails), 2)
		# Kunde zahlt jetzt per Lastschrift
		kunde = frappe.get_doc("Customer", k.name)
		self.assertEqual(kunde.tc_zahlungsweg, "Lastschrift")
		self.assertEqual(kunde.tc_mandatsreferenz, "TC-REV-0001")
		self.assertEqual(kunde.payment_terms, "SEPA-Lastschrift")
		# Betrag der Erteilung genau einmal erstattet, in Cent
		self.assertEqual(self.attrappe.auftraege[m.revolut_auftrag]["amount"], 100)
		self.assertEqual(self.attrappe.auftraege[m.revolut_auftrag]["refunds"], [100])
		self.assertTrue(m.pruefbetrag_erstattet)
		# Dieselbe Meldung noch einmal: nichts doppelt
		self.assertEqual(meldung({"event": "ORDER_COMPLETED", "order_id": m.revolut_auftrag})["ergebnis"], "bereits verarbeitet")
		self.assertEqual(self.attrappe.auftraege[m.revolut_auftrag]["refunds"], [100])

	def test_meldung_allein_gilt_nicht(self):
		k = self.kunde("luege")
		name = L.link_senden(k.name)
		L.mandat_auftrag(frappe.db.get_value("TC Lastschriftmandat", name, "link_schluessel"))
		auftrag = frappe.db.get_value("TC Lastschriftmandat", name, "revolut_auftrag")
		# Meldung behauptet „fertig“, Revolut sagt „pending“
		self.assertEqual(meldung({"event": "ORDER_COMPLETED", "order_id": auftrag})["ergebnis"], "offen")
		self.assertEqual(frappe.db.get_value("TC Lastschriftmandat", name, "status"), "Angefragt")
		self.assertEqual(frappe.db.get_value("Customer", k.name, "tc_zahlungsweg"), "Überweisung")
		# Später echt fertig: dieselbe Meldung wird dann verarbeitet
		self.attrappe.mandat_erteilen(auftrag)
		self.attrappe.abschliessen(auftrag)
		self.assertEqual(meldung({"event": "ORDER_COMPLETED", "order_id": auftrag})["ergebnis"], "aktiv")

	def test_mandat_scheitert(self):
		k = self.kunde("mandat-rot")
		name = L.link_senden(k.name)
		L.mandat_auftrag(frappe.db.get_value("TC Lastschriftmandat", name, "link_schluessel"))
		auftrag = frappe.db.get_value("TC Lastschriftmandat", name, "revolut_auftrag")
		self.attrappe.mandat_erteilen(auftrag)
		self.attrappe.scheitern(auftrag, "invalid_iban")
		self.assertEqual(meldung({"event": "ORDER_PAYMENT_FAILED", "order_id": auftrag})["ergebnis"], "fehlgeschlagen")
		self.assertEqual(frappe.db.get_value("TC Lastschriftmandat", name, "status"), "Fehlgeschlagen")
		self.assertEqual(frappe.db.get_value("Customer", k.name, "tc_zahlungsweg"), "Überweisung")
		self.assertTrue(any("invalid_iban" in a for a in self.alarme))

	def test_link_ungueltig_oder_abgelaufen(self):
		with self.assertRaises(frappe.PermissionError):
			L.mandat_auftrag("gibt-es-nicht")
		k = self.kunde("abgelaufen")
		name = L.link_senden(k.name)
		frappe.db.set_value("TC Lastschriftmandat", name, "link_gueltig_bis", add_days(today(), -1))
		with self.assertRaises(frappe.PermissionError):
			L.mandat_auftrag(frappe.db.get_value("TC Lastschriftmandat", name, "link_schluessel"))

	def test_link_nach_unterschrift(self):
		k = self.kunde("vertrag")
		L.nach_unterschrift(k.name, "unterzeichner@beispiel.invalid")
		m = frappe.get_doc("TC Lastschriftmandat", {"kunde": k.name})
		self.assertEqual(m.email, "unterzeichner@beispiel.invalid")
		self.assertEqual(m.status, "Angefragt")

	def test_widerruf_zurueck_zur_ueberweisung(self):
		k = self.kunde("widerruf")
		name = self.mandat_aktiv(k)
		L.mandat_widerrufen(name, "Kunde hat widerrufen")
		self.assertEqual(frappe.db.get_value("TC Lastschriftmandat", name, "status"), "Widerrufen")
		kunde = frappe.get_doc("Customer", k.name)
		self.assertEqual(kunde.tc_zahlungsweg, "Überweisung")
		self.assertFalse(kunde.tc_mandatsreferenz)
		# Im Verzeichnis aufbewahrt
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("TC Lastschriftmandat", name, ignore_permissions=True)

	# --- Einzug ---

	def test_einzug_frühestens_zwei_tage_nach_ankuendigung_und_eingang(self):
		k = self.kunde("eingang")
		mandat = self.mandat_aktiv(k)
		si = self.rechnung(k.name)
		self.assertTrue(si.tc_lastschrift)
		self.assertEqual(si.tc_mandatsreferenz, "TC-REV-0001")
		einzugstag = getdate(si.tc_einzugstag)
		# Nicht angekündigt (nicht verschickt): kein Einzug
		self.assertEqual(L.einzug_ausloesen(si.name, einzugstag), "nicht angekündigt")
		# Erst einen Tag vor dem Einzugstag verschickt: frühestens zwei Kalendertage danach
		self.ankuendigen(si.name, add_days(einzugstag, -1))
		self.assertEqual(L.einzug_ausloesen(si.name, add_days(einzugstag, -1)), "zu früh")
		self.assertEqual(L.einzug_ausloesen(si.name, einzugstag), "zu früh")
		self.assertFalse(frappe.db.exists("TC Lastschrift", {"rechnung": si.name}))
		self.assertEqual(L.einzuege_ausloesen(add_days(einzugstag, 1)).get("Ausgelöst"), 1)
		e = self.einzug(si.name)
		self.assertEqual(e.status, "Ausgelöst")
		self.assertEqual(Decimal(str(e.betrag)), Decimal(str(si.grand_total)).quantize(Decimal("0.01")))
		auftrag = self.attrappe.auftraege[e.revolut_auftrag]
		self.assertEqual(auftrag["amount"], L.cent(si.grand_total))
		self.assertEqual(auftrag["merchant_order_data"], {"reference": si.name})
		bezahlt = [a for a in self.attrappe.aufrufe if a[1].endswith("/payments")]
		self.assertEqual(bezahlt[-1][2]["saved_payment_method"]["initiator"], "merchant")
		self.assertEqual(bezahlt[-1][2]["saved_payment_method"]["type"], "sepa_direct_debit")
		self.assertEqual(frappe.db.get_value("TC Lastschriftmandat", mandat, "letzter_einzug"), getdate(today()))
		# Zweiter Lauf: nichts doppelt
		L.einzuege_ausloesen(add_days(einzugstag, 2))
		self.assertEqual(len([a for a in self.attrappe.aufrufe if a[0] == "POST" and a[1] == "/orders"]), 2)
		# Eingang bucht die Zahlung
		self.attrappe.abschliessen(e.revolut_auftrag)
		self.assertEqual(meldung({"event": "ORDER_COMPLETED", "order_id": e.revolut_auftrag})["ergebnis"], "eingegangen")
		e.reload()
		self.assertEqual(e.status, "Eingegangen")
		pe = frappe.get_doc("Payment Entry", e.zahlung)
		self.assertEqual(pe.docstatus, 1)
		self.assertEqual(pe.mode_of_payment, "SEPA-Lastschrift")
		self.assertEqual(Decimal(str(pe.paid_amount)).quantize(Decimal("0.01")), Decimal(str(e.betrag)).quantize(Decimal("0.01")))
		self.assertEqual(frappe.db.get_value("Sales Invoice", si.name, "outstanding_amount"), 0)
		self.assertEqual(meldung({"event": "ORDER_COMPLETED", "order_id": e.revolut_auftrag})["ergebnis"], "bereits verarbeitet")
		self.assertEqual(frappe.db.count("Payment Entry Reference", {"reference_name": si.name, "docstatus": 1}), 1)

	def test_fehlschlag_rechnung_bleibt_offen(self):
		k = self.kunde("fehlschlag")
		self.mandat_aktiv(k)
		si = self.rechnung(k.name)
		self.ankuendigen(si.name)
		L.einzuege_ausloesen(si.tc_einzugstag)
		e = self.einzug(si.name)
		self.attrappe.scheitern(e.revolut_auftrag)
		self.assertEqual(meldung({"event": "ORDER_PAYMENT_DECLINED", "order_id": e.revolut_auftrag})["ergebnis"], "fehlgeschlagen")
		e.reload()
		self.assertEqual(e.status, "Fehlgeschlagen")
		self.assertIn("insufficient_funds", e.grund)
		self.assertEqual(frappe.db.get_value("Sales Invoice", si.name, "outstanding_amount"), si.grand_total)
		self.assertTrue(any(si.name in a for a in self.alarme))
		# Kein zweiter Versuch ohne neue Ankündigung
		self.assertEqual(L.einzug_ausloesen(si.name, add_days(si.tc_einzugstag, 3)), "schon da")

	def test_revolut_lehnt_ab_oder_ist_nicht_erreichbar(self):
		k = self.kunde("ablehnung")
		self.mandat_aktiv(k)
		si = self.rechnung(k.name)
		self.ankuendigen(si.name)
		self.attrappe.ablehnen = 503
		self.assertEqual(L.einzug_ausloesen(si.name, si.tc_einzugstag), "Geplant")
		# Nächster Lauf setzt fort, mit demselben Auftrag
		self.assertEqual(L.einzug_ausloesen(si.name, si.tc_einzugstag), "Ausgelöst")
		self.assertEqual(len([a for a in self.attrappe.aufrufe if a[1] == "/orders" and a[0] == "POST"]), 2)
		k2 = self.kunde("ablehnung-422")
		self.mandat_aktiv(k2, "TC-REV-0002")
		si2 = self.rechnung(k2.name)
		self.ankuendigen(si2.name)
		self.attrappe.ablehnen = 422
		self.assertEqual(L.einzug_ausloesen(si2.name, si2.tc_einzugstag), "Fehlgeschlagen")

	def test_rueckgabe_oeffnet_die_rechnung(self):
		k = self.kunde("rueckgabe")
		self.mandat_aktiv(k)
		si = self.rechnung(k.name)
		self.ankuendigen(si.name)
		L.einzuege_ausloesen(si.tc_einzugstag)
		e = self.einzug(si.name)
		self.attrappe.abschliessen(e.revolut_auftrag)
		L.stuendlich()  # ohne Meldung: der Abgleich liest den Eingang nach
		e.reload()
		self.assertEqual(e.status, "Eingegangen")
		self.assertEqual(frappe.db.get_value("Sales Invoice", si.name, "outstanding_amount"), 0)
		streit = self.attrappe.streitfall(e.revolut_auftrag)
		self.assertEqual(meldung({"event": "DISPUTE_ACTION_REQUIRED", "dispute_id": streit})["ergebnis"], "zurückgegeben")
		e.reload()
		self.assertEqual(e.status, "Zurückgegeben")
		self.assertEqual(frappe.db.get_value("Payment Entry", e.zahlung, "docstatus"), 2)
		self.assertEqual(frappe.db.get_value("Sales Invoice", si.name, "outstanding_amount"), si.grand_total)
		self.assertTrue(any("zurückgegeben" in a for a in self.alarme))
		self.assertEqual(meldung({"event": "DISPUTE_ACTION_REQUIRED", "dispute_id": streit})["ergebnis"], "bereits verarbeitet")

	def test_ohne_passendes_mandat_kein_einzug(self):
		k = self.kunde("ohne-mandat")
		name = self.mandat_aktiv(k)
		si = self.rechnung(k.name)
		self.ankuendigen(si.name)
		L.mandat_widerrufen(name, "Test")
		self.assertEqual(L.einzug_ausloesen(si.name, si.tc_einzugstag), "Fehlgeschlagen")
		self.assertEqual(self.einzug(si.name).status, "Fehlgeschlagen")
		self.assertFalse([a for a in self.attrappe.aufrufe if a[1].endswith("/payments")])

	# --- Schalter und Rechte ---

	def test_schalter_aus(self):
		self.schalter(0)
		self.assertEqual(meldung({"event": "ORDER_COMPLETED", "order_id": "ord-0000-9999"})["ergebnis"], "ausgeschaltet")
		self.assertEqual(L.einzuege_ausloesen(), {})
		with self.assertRaises(frappe.ValidationError):
			L.link_senden(self.kunde("aus").name)
		self.assertFalse(self.attrappe.aufrufe)

	def test_schalter_ist_ab_werk_aus(self):
		feld = frappe.get_meta("TC Einstellungen").get_field("revolut_lastschrift_aktiv")
		self.assertEqual(str(feld.default), "0")

	def test_rechte(self):
		vertrieb = person("ae", "TC Vertrieb (AE)")
		buha = person("buha", "TC Buchhaltung")
		for doctype in ("TC Lastschriftmandat", "TC Lastschrift", "TC Revolut Meldung"):
			self.assertFalse(darf(vertrieb, doctype, "read"), doctype)
			self.assertTrue(darf(buha, doctype, "read"), doctype)
			self.assertFalse(darf(buha, doctype, "write"), doctype)
			self.assertFalse(darf(buha, doctype, "create"), doctype)
			self.assertFalse(darf(buha, doctype, "delete"), doctype)
		k = self.kunde("rechte")
		frappe.set_user(vertrieb)
		with self.assertRaises(frappe.PermissionError):
			L.mandat_link_senden(k.name)
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			L.mandat_widerrufen("MAN-00001")
		frappe.set_user("Administrator")

	def test_mandatsseite(self):
		from tc_backoffice.www import lastschrift as seite

		k = self.kunde("seite")
		name = L.link_senden(k.name)
		frappe.form_dict.schluessel = frappe.db.get_value("TC Lastschriftmandat", name, "link_schluessel")
		ctx = seite.get_context(frappe._dict())
		self.assertEqual(ctx.zustand, "offen")
		self.assertEqual(ctx.glaeubiger_id, "DE98ZZZ09999999999")
		frappe.form_dict.schluessel = "falsch"
		self.assertEqual(seite.get_context(frappe._dict()).zustand, "ungueltig")
		self.schalter(0)
		self.assertEqual(seite.get_context(frappe._dict()).zustand, "aus")
		frappe.form_dict.pop("schluessel", None)
