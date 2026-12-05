"""Abläufe gegen die Datenbank: Zuordnung, Dublette, Entwurf, Freigabe, Revolut und KI als Attrappen.

Alle Namen, Nummern und IBANs sind erfunden (IBANs aus Beispielen der Banken).
"""

import json
import os
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import nowdate

from tc_backoffice.bank_belege import revolut, umsaetze, zuordnung
from tc_backoffice.bank_belege.freigabe import automatik
from tc_backoffice.bank_belege.geld import betrag
from tc_backoffice.bank_belege.test_regeln import CAMT
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import STEUERVORLAGE, firma, konto

LIEFERANT = "TC Test Bürobedarf"
UST_ID = "DE999999999"
LIEFERANT_IBAN = "DE89370400440532013000"
KUNDE = "TC Test Bildungsträger"
BANKKONTO_NAME = "TC Testkonto Revolut"

KI_ANTWORT = {
	"lieferant_name": "Muster Bürobedarf",
	"ust_id": "DE 999 999 999",
	"iban": None,
	"rechnungsnummer": "RE-4711",
	"datum": "2026-12-01",
	"faellig": "2026-12-15",
	"waehrung": "EUR",
	"netto": 100.10,
	"steuer": 19.02,
	"brutto": 119.12,
	"positionen": [
		{"beschreibung": "Papier A4", "menge": 3, "einzelpreis": 10.01, "betrag": 30.03, "steuersatz": 19},
		{"beschreibung": "Toner", "menge": 1, "einzelpreis": 70.07, "betrag": 70.07, "steuersatz": 19},
	],
	"unsichere_felder": ["faellig"],
}


class KIAttrappe:
	"""Ersetzt den Client des Anbieters; merkt sich die Anfrage."""

	def __init__(self, antwort: dict, stop_reason="end_turn"):
		self.antwort, self.stop_reason, self.anfragen = antwort, stop_reason, []
		self.messages = self

	def create(self, **kwargs):
		self.anfragen.append(kwargs)
		return SimpleNamespace(
			stop_reason=self.stop_reason,
			content=[SimpleNamespace(type="text", text=json.dumps(self.antwort))],
		)


class Antwort:
	def __init__(self, status=200, daten=None, inhalt=b"", typ="application/json"):
		self.status_code, self.daten, self.content, self.headers = (
			status,
			daten,
			inhalt,
			{"Content-Type": typ},
		)
		self.ok = status < 400

	def json(self):
		return self.daten


class RevolutAttrappe:
	"""Antwortet wie die Revolut-API auf Token, Umsätze, Ausgaben und Beleg-Inhalt."""

	def __init__(self, transaktionen, ausgaben, beleg=None, token_status=200):
		self.transaktionen, self.ausgaben, self.beleg, self.aufrufe = (
			transaktionen,
			ausgaben,
			beleg or pdf(),
			[],
		)
		self.token_status = token_status

	def post(self, url, data=None, timeout=None):
		self.aufrufe.append(("POST", url, data))
		return Antwort(self.token_status, {"access_token": "zugriff-test", "expires_in": 2399})

	def get(self, url, params=None, headers=None, timeout=None):
		self.aufrufe.append(("GET", url, params))
		assert headers["Authorization"] == "Bearer zugriff-test"
		if url.endswith("/transactions"):
			return Antwort(daten=self.transaktionen)
		if url.endswith("/expenses"):
			return Antwort(daten=self.ausgaben)
		if url.endswith("/content"):
			return Antwort(inhalt=self.beleg, typ="application/pdf")
		return Antwort(404, {})


def pdf() -> bytes:
	"""Leeres, gültiges PDF (Frappe prüft hochgeladene PDFs)."""
	from io import BytesIO

	from pypdf import PdfWriter

	w = PdfWriter()
	w.add_blank_page(width=200, height=200)
	puffer = BytesIO()
	w.write(puffer)
	return puffer.getvalue()


def _schluessel() -> str:
	from cryptography.hazmat.primitives import serialization
	from cryptography.hazmat.primitives.asymmetric import rsa

	k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	return k.private_bytes(
		serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
	).decode()


class TestBankBelege(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.company = firma()
		if not frappe.db.exists("Bank", "TC Testbank"):
			frappe.get_doc({"doctype": "Bank", "bank_name": "TC Testbank"}).insert()
		# Ein Sachkonto trägt in ERPNext nur ein Bankkonto; die Einrichtung (BO-06) legt es auf 1800 an.
		cls.bankkonto = frappe.db.get_value(
			"Bank Account", {"account_name": BANKKONTO_NAME}, "name"
		) or frappe.db.get_value(
			"Bank Account",
			{"company": cls.company, "is_company_account": 1, "account": konto("1800")},
			"name",
		)
		if not cls.bankkonto:
			cls.bankkonto = (
				frappe.get_doc(
					{
						"doctype": "Bank Account",
						"account_name": BANKKONTO_NAME,
						"bank": "TC Testbank",
						"is_company_account": 1,
						"company": cls.company,
						"account": konto("1800"),
					}
				)
				.insert()
				.name
			)
		if not frappe.db.exists("Supplier", LIEFERANT):
			frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": LIEFERANT,
					"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
					"tax_id": UST_ID,
				}
			).insert()
		if not frappe.db.exists("Bank Account", {"party": LIEFERANT}):
			frappe.get_doc(
				{
					"doctype": "Bank Account",
					"account_name": "TC Test Lieferantenkonto",
					"bank": "TC Testbank",
					"party_type": "Supplier",
					"party": LIEFERANT,
					"iban": LIEFERANT_IBAN,
				}
			).insert()
		# Kunden heißen KD-<Debitorennummer>: über den Kundennamen suchen
		cls.kunde = frappe.db.get_value("Customer", {"customer_name": KUNDE}) or (
			frappe.get_doc({"doctype": "Customer", "customer_name": KUNDE, "customer_type": "Company"})
			.insert()
			.name
		)
		frappe.db.commit()

	def setUp(self):
		self.k = frappe.generate_hash(length=8).upper()
		e = frappe.get_single("TC Einstellungen")
		e.update(
			{"ki_aktiv": 1, "revolut_aktiv": 0, "beleg_toleranz": 0, "revolut_bankkonto": self.bankkonto}
		)
		e.save()

	def tearDown(self):
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		frappe.cache.delete_value(revolut.TOKEN_CACHE)
		frappe.flags.tc_automatik = None

	# Hilfen

	def _rechnung(self, menge=100) -> frappe.model.document.Document:
		si = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": self.company,
				"customer": self.kunde,
				"posting_date": nowdate(),
				"due_date": nowdate(),
				"items": [{"item_code": "UE-BASIC", "qty": menge, "rate": 0.20}],
			}
		)
		from erpnext.controllers.accounts_controller import get_taxes_and_charges

		vorlage = frappe.db.get_value(
			"Sales Taxes and Charges Template", {"company": self.company, "title": STEUERVORLAGE}, "name"
		)
		si.taxes_and_charges = vorlage
		si.set("taxes", get_taxes_and_charges("Sales Taxes and Charges Template", vorlage))
		si.insert()
		si.submit()
		return si

	def _umsatz(self, kennung, menge, text, referenz=""):
		return umsaetze.anlegen(
			self.bankkonto,
			umsaetze.Umsatz(f"{kennung}-{self.k}", nowdate(), betrag(menge), "EUR", text, referenz),
		)

	def _beleg(self, antwort=None, dateiname="rechnung.pdf", inhalt=None):
		inhalt = inhalt or pdf()
		datei = frappe.get_doc(
			{"doctype": "File", "file_name": dateiname, "content": inhalt, "is_private": 1}
		).insert()
		beleg = frappe.get_doc(
			{"doctype": "TC Beleg", "company": self.company, "datei": datei.file_url}
		).insert()
		antwort = dict(antwort or KI_ANTWORT)
		antwort["rechnungsnummer"] = (
			f"{antwort['rechnungsnummer']}-{self.k}" if antwort.get("rechnungsnummer") else None
		)
		attrappe = KIAttrappe(antwort)
		with patch("tc_backoffice.bank_belege.ki._client", return_value=attrappe):
			beleg.auslesen()
		beleg.reload()
		return beleg, attrappe

	# Bank

	def test_zuordnung_ueber_rechnungsnummer(self):
		si = self._rechnung()
		self.assertEqual(betrag(si.grand_total), betrag("23.80"))
		bt = self._umsatz("T-ZU-1", si.grand_total, f"Zahlung {si.name.lower()} danke")
		doc = frappe.get_doc("Bank Transaction", bt)
		self.assertEqual(
			(doc.tc_zuordnung, doc.tc_vorschlag_typ, doc.tc_vorschlag),
			("Vorschlag", "Sales Invoice", si.name),
		)
		self.assertEqual(
			frappe.db.count("Payment Entry", {"docstatus": 1, "reference_no": f"T-ZU-1-{self.k}"}),
			0,
			"Vorschlag bucht nichts",
		)

		pe = zuordnung.vorschlag_buchen(bt)
		self.assertEqual(frappe.db.get_value("Payment Entry", pe, "docstatus"), 1)
		self.assertEqual(
			betrag(frappe.db.get_value("Sales Invoice", si.name, "outstanding_amount")), betrag(0)
		)
		doc.reload()
		self.assertEqual(betrag(doc.unallocated_amount), betrag(0))
		self.assertEqual(doc.tc_zuordnung, "Gebucht")

	def test_zuordnung_betrag_weicht_ab_und_kein_treffer(self):
		si = self._rechnung()
		bt = self._umsatz("T-ZU-2", "20.00", si.name)
		doc = frappe.get_doc("Bank Transaction", bt)
		self.assertEqual(doc.tc_zuordnung, "Betrag weicht ab")
		self.assertRaises(frappe.ValidationError, zuordnung.vorschlag_buchen, bt)
		bt2 = self._umsatz("T-ZU-3", "23.80", "Ohne Bezug")
		self.assertEqual(frappe.db.get_value("Bank Transaction", bt2, "tc_zuordnung"), "Kein Treffer")

	def test_umsatz_dublette(self):
		self.assertTrue(self._umsatz("T-DUP-1", "5.00", "Gebühr"))
		self.assertIsNone(self._umsatz("T-DUP-1", "5.00", "Gebühr"))
		self.assertEqual(frappe.db.count("Bank Transaction", {"transaction_id": f"T-DUP-1-{self.k}"}), 1)

	def test_kontoauszug_einlesen(self):
		inhalt = CAMT.replace(b"REF-0001", f"REF-{self.k}".encode()).replace(
			b"RE-4711", f"RE-{self.k}".encode()
		)
		datei = frappe.get_doc(
			{"doctype": "File", "file_name": "auszug.xml", "content": inhalt, "is_private": 1}
		).insert()
		auszug = frappe.get_doc(
			{"doctype": "TC Kontoauszug", "bank_account": self.bankkonto, "datei": datei.file_url}
		).insert()
		auszug.einlesen()
		self.assertEqual((auszug.status, auszug.anzahl_neu, auszug.anzahl_doppelt), ("Eingelesen", 2, 0))
		zweiter = frappe.get_doc(
			{"doctype": "TC Kontoauszug", "bank_account": self.bankkonto, "datei": datei.file_url}
		).insert()
		zweiter.einlesen()
		self.assertEqual((zweiter.anzahl_neu, zweiter.anzahl_doppelt), (0, 2))

	def test_automatik_bucht_keine_zahlung(self):
		si = self._rechnung()
		bt = self._umsatz("T-AUTO-1", si.grand_total, si.name)
		with automatik():
			self.assertRaises(frappe.ValidationError, zuordnung.vorschlag_buchen, bt)
			from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

			pe = get_payment_entry("Sales Invoice", si.name)
			pe.reference_no, pe.reference_date = "x", nowdate()
			pe.insert()
			self.assertRaises(frappe.ValidationError, pe.submit)

	# Belege

	def test_beleg_auslesen_pruefen(self):
		beleg, attrappe = self._beleg()
		self.assertEqual(beleg.status, "Geprüft", beleg.hinweise)
		self.assertEqual(beleg.supplier, LIEFERANT, "Zuordnung über USt-ID")
		self.assertEqual(beleg.ust_id, UST_ID)
		self.assertEqual(beleg.unsichere_felder, "faellig")
		self.assertEqual(len(beleg.positionen), 2)
		self.assertEqual(betrag(beleg.brutto), betrag("119.12"))
		anfrage = attrappe.anfragen[0]
		self.assertEqual(anfrage["output_config"]["format"]["type"], "json_schema")
		self.assertEqual(anfrage["messages"][0]["content"][0]["type"], "document")

	def test_lieferant_ueber_iban(self):
		beleg, _ = self._beleg(
			dict(KI_ANTWORT, ust_id=None, iban="DE89 3704 0044 0532 0130 00", rechnungsnummer="RE-IBAN-1")
		)
		self.assertEqual(beleg.supplier, LIEFERANT)

	def test_summen_falsch_ergibt_hinweis(self):
		beleg, _ = self._beleg(dict(KI_ANTWORT, brutto=119.13, rechnungsnummer="RE-SUM-1"))
		self.assertEqual(beleg.status, "Prüfung offen")
		self.assertFalse(beleg.summen_ok)
		self.assertIn("Brutto", beleg.hinweise)

	def test_entwurf_wird_nicht_gebucht(self):
		beleg, _ = self._beleg(dict(KI_ANTWORT, rechnungsnummer="RE-ENT-1"))
		name = beleg.entwurf_anlegen()
		pi = frappe.get_doc("Purchase Invoice", name)
		self.assertEqual(pi.docstatus, 0, "Entwurf, nicht gebucht")
		self.assertEqual(
			(pi.supplier, pi.bill_no, pi.tc_beleg), (LIEFERANT, f"RE-ENT-1-{self.k}", beleg.name)
		)
		self.assertEqual(betrag(pi.net_total), betrag("100.10"))
		self.assertEqual(betrag(pi.grand_total), betrag("119.12"))
		self.assertEqual(frappe.db.get_value("TC Beleg", beleg.name, "status"), "Entwurf angelegt")
		self.assertTrue(
			frappe.db.exists("File", {"attached_to_doctype": "Purchase Invoice", "attached_to_name": name})
		)
		self.assertEqual(frappe.db.count("GL Entry", {"voucher_no": name}), 0)
		# Freigabe durch einen Menschen
		pi.submit()
		self.assertEqual(frappe.db.get_value("TC Beleg", beleg.name, "status"), "Gebucht")

	def test_automatik_bucht_keinen_beleg(self):
		beleg, _ = self._beleg(dict(KI_ANTWORT, rechnungsnummer="RE-AUTO-1"))
		pi = frappe.get_doc("Purchase Invoice", beleg.entwurf_anlegen())
		with automatik():
			self.assertRaises(frappe.ValidationError, pi.submit)
		self.assertEqual(frappe.db.get_value("Purchase Invoice", pi.name, "docstatus"), 0)

	def test_hinweise_muessen_bestaetigt_werden(self):
		beleg, _ = self._beleg(dict(KI_ANTWORT, brutto=119.13, rechnungsnummer="RE-HIN-1"))
		pi = frappe.get_doc("Purchase Invoice", beleg.entwurf_anlegen())
		self.assertRaises(frappe.ValidationError, pi.submit)
		pi.reload()
		pi.tc_pruefung_bestaetigt = 1
		pi.save()
		pi.submit()
		self.assertEqual(pi.docstatus, 1)

	def test_dublette_erkannt(self):
		erster, _ = self._beleg(dict(KI_ANTWORT, rechnungsnummer="RE-DUP-1"))
		frappe.get_doc("Purchase Invoice", erster.entwurf_anlegen()).submit()
		zweiter, _ = self._beleg(dict(KI_ANTWORT, rechnungsnummer="RE-DUP-1"))
		self.assertEqual(zweiter.status, "Prüfung offen")
		self.assertEqual(
			zweiter.dublette,
			erster.purchase_invoice or frappe.db.get_value("TC Beleg", erster.name, "purchase_invoice"),
		)
		self.assertEqual(zweiter.dublette_beleg, erster.name)
		self.assertRaises(frappe.ValidationError, zweiter.entwurf_anlegen)

	def test_e_rechnung_ohne_ki(self):
		beleg, attrappe = self._beleg(dateiname="xrechnung.xml", inhalt=b"<Invoice/>")
		self.assertEqual(beleg.status, "E-Rechnung")
		self.assertEqual(attrappe.anfragen, [])

	def test_ki_aus_oder_fehler(self):
		frappe.db.set_single_value("TC Einstellungen", "ki_aktiv", 0)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		beleg, attrappe = self._beleg()
		self.assertEqual(beleg.status, "Fehler")
		self.assertEqual(attrappe.anfragen, [])
		frappe.db.set_single_value("TC Einstellungen", "ki_aktiv", 1)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		datei = frappe.get_doc(
			{"doctype": "File", "file_name": "r.pdf", "content": pdf(), "is_private": 1}
		).insert()
		beleg = frappe.get_doc(
			{"doctype": "TC Beleg", "company": self.company, "datei": datei.file_url}
		).insert()
		with patch("tc_backoffice.bank_belege.ki._client", return_value=KIAttrappe(KI_ANTWORT, "max_tokens")):
			beleg.auslesen()
		self.assertEqual(beleg.status, "Fehler")

	def test_ki_nur_in_der_eu(self):
		e = frappe.get_single("TC Einstellungen")
		e.ki_anbieter = "Amazon Bedrock"
		e.ki_region = "us-east-1"
		self.assertRaises(frappe.ValidationError, e.save)
		e.reload()
		for region in ("eu-central-1", "eu", "europe-west3"):
			e.ki_region = region
			e.save()
		frappe.db.set_single_value("TC Einstellungen", {"ki_anbieter": "Claude API", "ki_region": "eu-central-1"})

	def test_claude_api_zum_testen(self):
		from tc_backoffice.bank_belege import ki

		e = SimpleNamespace(ki_anbieter="Claude API", ki_modell="anthropic.claude-haiku-5-5")
		self.assertEqual(ki.modell(e), "claude-haiku-5-5")
		e.ki_anbieter = "Amazon Bedrock"
		e.ki_modell = "claude-haiku-5-5"
		self.assertEqual(ki.modell(e), "anthropic.claude-haiku-5-5")
		# Ohne Schlüssel kein Aufruf; der Schlüssel kommt aus dem Container, nie aus dem Repository
		e = frappe.get_single("TC Einstellungen")
		e.ki_anbieter = "Claude API"
		with patch.dict(os.environ, {}, clear=False):
			os.environ.pop("TC_ANTHROPIC_SCHLUESSEL", None)
			with patch.object(e, "get_password", return_value=None), patch.dict(frappe.conf, {"tc_anthropic_schluessel": None}):
				self.assertRaises(ki.KIFehler, ki._client, e)
			# Das Paket anthropic als Attrappe: Es fehlt im Entwicklungs-Image, und es wird nichts gesendet
			paket = SimpleNamespace(Anthropic=lambda api_key: SimpleNamespace(api_key=api_key))
			with (
				patch.dict(os.environ, {"TC_ANTHROPIC_SCHLUESSEL": "attrappe"}),
				patch.object(e, "get_password", return_value=None),
				patch.dict("sys.modules", {"anthropic": paket}),
			):
				self.assertEqual(ki._client(e).api_key, "attrappe")

	# Revolut

	def test_revolut_abruf(self):
		si = self._rechnung()
		e = frappe.get_single("TC Einstellungen")
		e.update(
			{
				"revolut_aktiv": 1,
				"revolut_client_id": "client-test",
				"revolut_aussteller": "backoffice.example.org",
				"revolut_privater_schluessel": _schluessel(),
				"revolut_refresh_token": "refresh-test",
				"revolut_abruf_ab": "2026-11-01",
				"revolut_konto_id": "konto-a",
				"ki_aktiv": 0,
			}
		)
		e.save()
		transaktionen = [
			{
				"id": f"rv-1-{self.k}",
				"state": "completed",
				"created_at": f"{nowdate()}T09:00:00Z",
				"completed_at": f"{nowdate()}T09:00:00Z",
				"reference": si.name,
				"legs": [
					{
						"leg_id": "a",
						"account_id": "konto-a",
						"amount": float(si.grand_total),
						"currency": "EUR",
						"description": "Eingang",
					}
				],
			},
			{
				"id": f"rv-2-{self.k}",
				"state": "completed",
				"created_at": f"{nowdate()}T10:00:00Z",
				"merchant": {"name": "Muster Café"},
				"legs": [
					{
						"leg_id": "b",
						"account_id": "konto-a",
						"amount": -12.5,
						"currency": "EUR",
						"description": "Kartenzahlung",
					}
				],
			},
			{
				"id": f"rv-3-{self.k}",
				"state": "pending",
				"created_at": f"{nowdate()}T11:00:00Z",
				"legs": [{"leg_id": "c", "account_id": "konto-a", "amount": -3, "currency": "EUR"}],
			},
		]
		ausgaben = [
			{
				"id": f"ex-1-{self.k}",
				"transaction_id": f"rv-2-{self.k}",
				"receipt_ids": ["rc-1"],
				"expense_date": f"{nowdate()}T10:00:00Z",
			}
		]
		attrappe = RevolutAttrappe(transaktionen, ausgaben)
		with patch("tc_backoffice.meldungen.herzschlag") as herz:
			self.assertEqual(revolut.abrufen(attrappe), {"umsaetze": 2, "belege": 1})
			herz.assert_called_once()
		token = [a for a in attrappe.aufrufe if a[0] == "POST"]
		self.assertEqual(len(token), 1)
		self.assertEqual(token[0][2]["grant_type"], "refresh_token")
		self.assertEqual(
			frappe.db.get_value("Bank Transaction", {"transaction_id": f"rv-1-{self.k}"}, "tc_zuordnung"),
			"Vorschlag",
		)
		self.assertFalse(frappe.db.exists("Bank Transaction", {"transaction_id": f"rv-3-{self.k}"}))
		beleg = frappe.get_doc("TC Beleg", {"revolut_ausgabe": f"ex-1-{self.k}/rc-1"})
		self.assertEqual(beleg.quelle, "Revolut")
		bt = frappe.db.get_value("Bank Transaction", {"transaction_id": f"rv-2-{self.k}"}, "name")
		self.assertEqual(beleg.bank_transaction, bt, "Kartenzahlung mit Beleg verknüpft")
		self.assertEqual(frappe.db.get_value("Bank Transaction", bt, "tc_beleg"), beleg.name)
		# zweiter Abruf: nichts doppelt
		self.assertEqual(
			revolut.abrufen(RevolutAttrappe(transaktionen, ausgaben)), {"umsaetze": 0, "belege": 0}
		)
		self.assertEqual(
			frappe.db.count("Payment Entry", {"reference_no": si.name, "docstatus": 1}),
			0,
			"Abruf bucht nichts",
		)

	def test_revolut_aus_ruft_nichts_auf(self):
		attrappe = RevolutAttrappe([], [])
		self.assertIsNone(revolut.abrufen(attrappe))
		self.assertEqual(attrappe.aufrufe, [])

	def test_revolut_fehler_meldet(self):
		frappe.db.set_single_value("TC Einstellungen", "revolut_aktiv", 1)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		with (
			patch("tc_backoffice.meldungen.raven_melden") as raven,
			patch("tc_backoffice.meldungen.herzschlag") as herz,
		):
			self.assertIsNone(revolut.abrufen(RevolutAttrappe([], [], token_status=401)))
			raven.assert_called_once()
			self.assertEqual(herz.call_args.args[0], "down")

	# Rechte

	def test_rechte(self):
		email = "tc-test-vertrieb@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Test",
					"send_welcome_email": 0,
					"roles": [{"role": "Sales User"}],
				}
			).insert()
		buchhaltung = "tc-test-buchhaltung@example.com"
		if not frappe.db.exists("User", buchhaltung):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": buchhaltung,
					"first_name": "Test",
					"send_welcome_email": 0,
					"roles": [{"role": "Accounts User"}],
				}
			).insert()
		for doctype in ("TC Beleg", "TC Kontoauszug"):
			self.assertFalse(frappe.has_permission(doctype, "read", user=email), doctype)
			self.assertTrue(frappe.has_permission(doctype, "create", user=buchhaltung), doctype)
			self.assertFalse(frappe.has_permission(doctype, "delete", user=buchhaltung), doctype)
		frappe.set_user(email)
		try:
			bt = self._umsatz_als_admin()
			self.assertRaises(frappe.PermissionError, zuordnung.vorschlag_buchen, bt)
		finally:
			frappe.set_user("Administrator")

	def _umsatz_als_admin(self):
		nutzer = frappe.session.user
		frappe.set_user("Administrator")
		bt = self._umsatz("T-RECHT-1", "1.00", "x")
		frappe.set_user(nutzer)
		return bt
