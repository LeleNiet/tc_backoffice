"""BO-13: Durchstich vom gewonnenen Deal bis zur verschickten Rechnung, gegen den Produkt-Simulator.

Fünf heikle Fälle in einem Lauf: unbezahlte Rechnung, Kündigung zum 15., Kündigung im ersten Monat,
Paketwechsel zur Monatsmitte, Jahresvertrag mit Nachlass. Die Abo-Zeiträume liegen in der Zukunft,
damit ERPNext beim Anlegen nichts nachberechnet; jeder Monat wird mit festem Buchungstag abgeschlossen.
Testdaten ohne echte Personen.
"""

import os
from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import abo, abrechnung, produkt, rechnungslauf, wechsel
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, sim
from tc_backoffice.einrichtung.test_rechnungslauf import firma_fuer_e_rechnung
from tc_backoffice.einrichtung.test_rechte import person
from tc_backoffice.einrichtung.test_vertrieb import deal, vertrag_felder

R = rechnungslauf
GRUNDGEBUEHR = Decimal("99.00")
EINSTELLUNGEN = ("produkt_aktiv", "produkt_url", "bundesland_sitz", "versand_aktiv", "rechnung_kontakt", "jahresvertrag_nachlass")


def d(wert) -> Decimal:
	return Decimal(str(wert))


class TestDurchstich(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.kontakt = firma_fuer_e_rechnung()
		frappe.db.commit()
		frappe.local.conf.host_name = "http://frontend:8080"

	def setUp(self):
		self.vorher = {f: frappe.db.get_single_value("TC Einstellungen", f) for f in EINSTELLUNGEN}
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.update(
			{
				"produkt_aktiv": 1,
				"produkt_url": SIM + "/api/betreiber/v1",
				"bundesland_sitz": "Nordrhein-Westfalen",
				"versand_aktiv": 1,
				"rechnung_kontakt": self.kontakt,
				"jahresvertrag_nachlass": 20,
			}
		)
		doc.save()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		# Grundgebühr 99 € für die Anteile; die Preisliste der Einrichtung hat 0 € bis zur Festlegung
		self.preis = frappe.db.get_value(
			"Item Price", {"item_code": abo.GRUNDGEBUEHR_ARTIKEL, "price_list": "Standard Selling"}, ["name", "price_list_rate"], as_dict=True
		)
		frappe.db.set_value("Item Price", self.preis.name, "price_list_rate", float(GRUNDGEBUEHR))
		sim("/sim/zuruecksetzen", {"anzahl": 0})

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		frappe.db.set_value("Item Price", self.preis.name, "price_list_rate", self.preis.price_list_rate)
		for feld, wert in self.vorher.items():
			frappe.db.set_single_value("TC Einstellungen", feld, wert)
		sim("/sim/zuruecksetzen")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	# --- Vertrag bis Rechnung -----------------------------------------------------------------

	def _vertrag(self, kurz: str, paket="premium", laufzeit="Monat", start="2027-02-01"):
		"""Deal bis „Gewonnen“: Kunde, Abo und Mandant. Die Rechnungsanschrift entsteht aus der Anschrift am Deal."""
		zusatz = frappe.generate_hash(length=4)
		name = f"Testträger Durchstich {kurz} {zusatz}"
		dl = deal(organization_name=name, email=f"gf@ds-{kurz}.invalid")
		dl.update({"status": "Demo", "tc_einwaende": "keine", "tc_wettbewerber": "keiner", "tc_entscheidungsweg": "GF"})
		dl.save()
		dl.update(
			{
				"status": "Vertrag",
				**vertrag_felder(),
				"tc_paket": paket,
				"tc_laufzeit": laufzeit,
				"tc_startdatum": start,
				"tc_kurzname": f"ds-{kurz}-{zusatz}",
				"tc_unterzeichner_email": f"gf@ds-{kurz}-{zusatz}.invalid",
				"tc_einrichtung_name": "Eva Test",
				"tc_einrichtung_email": f"eva@ds-{kurz}.invalid",
			}
		)
		dl.save()
		dl.status = "Gewonnen"
		dl.save()
		kunde = frappe.db.get_value("Customer", {"tc_crm_deal": dl.name}, "name")
		# Die Rechnungsanschrift kommt aus dem Deal (Pflicht ab „Vertrag“); eine zweite von Hand gibt es hier bewusst nicht.
		anschrift = frappe.db.get_value("Dynamic Link", {"parenttype": "Address", "link_doctype": "Customer", "link_name": kunde}, "parent")
		# Ohne E-Mail-Adresse an der Rechnungsanschrift scheitert die E-Rechnung („Buyer electronic address MUST be provided“).
		self.assertEqual(
			frappe.db.get_value("Address", anschrift, ["address_line1", "pincode", "city", "email_id"]),
			("Musterstraße 1", "10115", "Berlin", f"gf@ds-{kurz}-{zusatz}.invalid"),
		)
		auftrag = frappe.db.get_value("TC Produktauftrag", {"kunde": kunde, "art": "mandant_anlegen"}, "name")
		self.assertEqual(ausfuehren(auftrag).status, "Erledigt")
		haupt = wechsel.haupt_abo_des_kunden(kunde)
		self.assertTrue(haupt)
		return kunde, haupt, produkt.kundennummer(kunde)

	def _monat(self, abo_name, nummer, monat, zeilen, nachtraege=(), erzeugen=True):
		"""Monatsabschluss: Nutzung im Produkt, Entwurf aus dem Abo, Verbrauchszeilen, Prüfung, Versand."""
		sim(
			"/sim/nutzung",
			{
				"kundennummer": nummer,
				"monat": monat,
				"zeilen": [{"standort_id": s, "standort_name": f"Standort {s}", "paket": p, "ue": u} for s, p, u in zeilen],
				"nachtraege": [
					{"standort_id": s, "standort_name": f"Standort {s}", "paket": p, "ue": u, "leistungsmonat": m}
					for s, p, u, m in nachtraege
				],
			},
		)
		anfang = abrechnung.monatsanfang(monat)
		if erzeugen:
			frappe.get_doc("Subscription", abo_name).process(posting_date=frappe.utils.get_last_day(anfang))
		rechnung = frappe.db.get_value(
			"Sales Invoice", {"subscription": abo_name, "from_date": anfang, "docstatus": 0, "is_return": 0}, "name"
		)
		self.assertTrue(rechnung, f"Kein Entwurf für {monat}")
		self.assertTrue(abrechnung.zeilen_anhaengen(rechnung))
		lauf = f"{abo_name}-{monat}"
		schritt = R.fortsetzen(lauf)
		self.assertEqual(schritt, R.VERSENDET, frappe.db.get_value("TC Rechnungslauf", lauf, "befunde"))
		# beim Buchen bekommt der Entwurf seine RE-Nummer; der Lauf verweist auf sie
		return frappe.get_doc("Sales Invoice", frappe.db.get_value("TC Rechnungslauf", lauf, "rechnung"))

	def _zeilen(self, rechnung, artikel):
		return [z for z in rechnung.items if z.item_code == artikel]

	def _preis(self, paket):
		return abrechnung.listenpreis(abrechnung.PAKET_ARTIKEL[paket], "Standard Selling")

	def _status(self, nummer):
		return frappe.db.get_value("TC Mandantenstatus", nummer, ["zustand", "grund"])

	# --- Die fünf Fälle ------------------------------------------------------------------------

	def test_1_unbezahlte_rechnung(self):
		from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

		kunde, a, nummer = self._vertrag("offen")
		februar = self._monat(a, nummer, "2027-02", [("st1", "premium", "10.00")])
		self.assertEqual(februar.outstanding_amount, februar.grand_total)
		# Die offene Februar-Rechnung hält den März nicht auf
		maerz = self._monat(a, nummer, "2027-03", [("st1", "premium", "12.00")])
		self.assertEqual(maerz.docstatus, 1)
		# Nach der 2. Mahnung: Nur-Lese-Zugang mit Freigabe eines Gründers
		frappe.set_user(person("gf", "TC Geschäftsführung"))
		auftrag = wechsel.einschraenkung_setzen(kunde, "zahlungsverzug", "2. Mahnung ohne Zahlung, Anruf erfolgt")
		frappe.set_user("Administrator")
		ausfuehren(auftrag)
		self.assertEqual(self._status(nummer), ("nur_lesen", "zahlungsverzug"))
		# Zahlung geht ein: die Einschränkung wegen Zahlungsverzug fällt automatisch
		zahlung = get_payment_entry("Sales Invoice", februar.name)
		zahlung.reference_no = "TEST-ZAHLUNG"
		zahlung.reference_date = februar.posting_date
		zahlung.insert(ignore_permissions=True)
		zahlung.submit()
		self.assertEqual(frappe.db.get_value("Sales Invoice", februar.name, "outstanding_amount"), 0)
		offen = frappe.get_all("TC Produktauftrag", filters={"kundennummer": nummer, "art": "einschraenkung", "status": "Offen"}, pluck="name")
		self.assertEqual(len(offen), 1)
		ausfuehren(offen[0])
		self.assertEqual(self._status(nummer), ("aktiv", None))

	def test_2_kuendigung_zum_15(self):
		kunde, a, nummer = self._vertrag("kuend15")
		februar = self._monat(a, nummer, "2027-02", [("st1", "premium", "5.00")])
		self.assertEqual(d(self._zeilen(februar, abo.GRUNDGEBUEHR_ARTIKEL)[0].amount), GRUNDGEBUEHR)
		self.assertEqual(abo.kuendigen(a, eingang="2027-02-10")["zum"], "2027-03-15")
		maerz = self._monat(a, nummer, "2027-03", [("st1", "premium", "4.00")])
		self.assertEqual(str(maerz.to_date), "2027-03-15")
		# 15 von 31 Tagen: 99 × 15 / 31 = 47,90
		self.assertEqual(d(self._zeilen(maerz, abo.GRUNDGEBUEHR_ARTIKEL)[0].amount), d("47.90"))
		self.assertEqual(
			abrechnung.cent(self._zeilen(maerz, "UE-PREMIUM")[0].amount), abrechnung.zeilenbetrag("4.00", self._preis("premium"))
		)
		# Am letzten Vertragstag noch aktiv, am Tag danach nur lesen mit Grund Vertragsende
		wechsel.vertragsende_pruefen(heute="2027-03-15")
		self.assertFalse(frappe.db.exists("TC Einschraenkung", {"kunde": kunde}))
		wechsel.vertragsende_pruefen(heute="2027-03-16")
		ausfuehren(frappe.db.get_value("TC Produktauftrag", {"kundennummer": nummer, "art": "einschraenkung", "status": "Offen"}, "name"))
		self.assertEqual(self._status(nummer), ("nur_lesen", "vertragsende"))
		with self.assertRaises(frappe.ValidationError):
			wechsel.aufheben(kunde, "zahlungsverzug")

	def test_3_kuendigung_im_ersten_monat(self):
		kunde, a, nummer = self._vertrag("erster", start="2027-04-10")
		self.assertEqual(abo.kuendigen(a, eingang="2027-03-01")["zum"], "2027-04-15")
		# ERPNext erlaubt im ersten Monat kein Enddatum: die Schlussrechnung entsteht sofort als Entwurf
		self.assertEqual(frappe.db.get_value("Subscription", a, "status"), "Cancelled")
		schluss = self._monat(a, nummer, "2027-04", [("st1", "premium", "2.50")], erzeugen=False)
		self.assertEqual((str(schluss.from_date), str(schluss.to_date)), ("2027-04-01", "2027-04-15"))
		# 10. bis 15. April: 6 von 30 Tagen, 99 × 6 / 30 = 19,80
		self.assertEqual(d(self._zeilen(schluss, abo.GRUNDGEBUEHR_ARTIKEL)[0].amount), d("19.80"))
		self.assertEqual(frappe.db.count("Sales Invoice", {"subscription": a, "docstatus": 1}), 1)

	def test_4_paketwechsel_zur_monatsmitte(self):
		kunde, a, nummer = self._vertrag("wechsel", paket="premium", start="2027-03-01")
		self._monat(a, nummer, "2027-03", [("st1", "premium", "6.00")])
		# Downgrade, Wunsch am 10.3.: das Produkt setzt Basic ab 16.4. (Frist ein Monat, zur Monatsmitte)
		auftrag = produkt.auftrag_anlegen(
			"paketwechsel", nummer, {"kundennummer": nummer, "abo": a, "daten": {"paket": "basic", "eingang": "2027-03-10"}}, kunde=kunde
		)
		antwort = frappe.parse_json(ausfuehren(auftrag).antwort)
		self.assertEqual((antwort["art"], antwort["ab"]), ("downgrade", "2027-04-16"))
		self.assertEqual(wechsel.paket_am(a, "2027-04-15"), "Premium")
		self.assertEqual(wechsel.paket_am(a, "2027-04-16"), "Basic")
		# Das Produkt ordnet die UE im April dem Paket des Tages zu; jede Zeile hat ihren Preis
		april = self._monat(a, nummer, "2027-04", [("st1", "premium", "8.00"), ("st1", "basic", "6.00")])
		premium, basic = self._zeilen(april, "UE-PREMIUM")[0], self._zeilen(april, "UE-BASIC")[0]
		self.assertEqual(abrechnung.cent(premium.amount), abrechnung.zeilenbetrag("8.00", self._preis("premium")))
		self.assertEqual(abrechnung.cent(basic.amount), abrechnung.zeilenbetrag("6.00", self._preis("basic")))

	def test_5_jahresvertrag_mit_nachlass(self):
		kunde, a, nummer = self._vertrag("jahr", laufzeit="Jahr", start="2027-02-15")
		werte = frappe.db.get_value("Subscription", a, ["tc_laufzeitbeginn", "tc_laufzeitende", "tc_nachlass"], as_dict=True)
		self.assertEqual((str(werte.tc_laufzeitbeginn), str(werte.tc_laufzeitende), d(werte.tc_nachlass)), ("2027-03-01", "2028-02-29", d(20)))
		self.assertEqual(str(frappe.db.get_value("TC Mandantenstatus", nummer, "laufzeit_ende")), "2028-02-29")
		# Februar vor der Laufzeit: Grundgebühr anteilig ab 15.2. (14 von 28 Tagen = 49,50), UE ohne Nachlass
		februar = self._monat(a, nummer, "2027-02", [("st1", "premium", "10.00")])
		self.assertEqual(d(self._zeilen(februar, abo.GRUNDGEBUEHR_ARTIKEL)[0].amount), d("49.50"))
		self.assertFalse(self._zeilen(februar, "UE-PREMIUM")[0].discount_percentage)
		# März in der Laufzeit: 20 % auf die UE als Zeilenrabatt, Grundgebühr voll
		maerz = self._monat(a, nummer, "2027-03", [("st1", "premium", "12.25")])
		ue = self._zeilen(maerz, "UE-PREMIUM")[0]
		self.assertEqual(d(ue.discount_percentage), d(20))
		self.assertEqual(abrechnung.cent(ue.amount), abrechnung.zeilenbetrag("12.25", abrechnung.einzelpreis(self._preis("premium"), 20)))
		grund = self._zeilen(maerz, abo.GRUNDGEBUEHR_ARTIKEL)[0]
		self.assertEqual((d(grund.amount), grund.discount_percentage or 0), (GRUNDGEBUEHR, 0))
		# Downgrade in der Laufzeit: vorgemerkt bis nach dem Laufzeitende
		auftrag = produkt.auftrag_anlegen(
			"paketwechsel", nummer, {"kundennummer": nummer, "abo": a, "daten": {"paket": "basic", "eingang": "2027-03-10"}}, kunde=kunde
		)
		antwort = frappe.parse_json(ausfuehren(auftrag).antwort)
		self.assertEqual((antwort["ab"], antwort["vorgemerkt"]), ("2028-03-01", True))
		self.assertEqual(wechsel.paket_am(a, "2028-02-29"), "Premium")
