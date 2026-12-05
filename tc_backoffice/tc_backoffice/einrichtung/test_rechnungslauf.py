"""BO-12: Prüfung, Buchung, Versand. Testdaten ohne echte Personen; Mails bleiben in der Warteschlange."""

import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import abo, abrechnung, produkt, rechnungslauf
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, sim
from tc_backoffice.einrichtung.test_rechte import person
from tc_backoffice.rechnung.test_rechnung import _adresse, _kunde

R = rechnungslauf
GEAENDERT = ("produkt_aktiv", "produkt_url", "bundesland_sitz", "versand_aktiv", "rechnung_kontakt", "rechnung_obergrenze", "abweichung_vormonat", "gutschrift_freigabe_ab")


def firma_fuer_e_rechnung() -> str:
	"""Firma, Anschrift, Ansprechpartner und Postausgang, wie sie eine XRechnung und der Versand brauchen."""
	company = frappe.get_doc("Company", firma())
	company.tax_id = company.tax_id or "DE123456789"
	company.phone_no = company.phone_no or "+49 30 1234567"
	company.email = company.email or "buchhaltung@example.org"
	company.save(ignore_permissions=True)
	_adresse("TC Test Firmensitz", "Company", firma(), is_your_company_address=1)
	kontakt = frappe.db.get_value("Contact", {"first_name": "Rechnungsstelle Test"}, "name")
	if not kontakt:
		kontakt = (
			frappe.get_doc(
				{
					"doctype": "Contact",
					"first_name": "Rechnungsstelle Test",
					"email_ids": [{"email_id": "rechnung@example.org", "is_primary": 1}],
					"phone_nos": [{"phone": "+49 30 1234567", "is_primary_phone": 1}],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
	if not frappe.db.exists("Email Account", "TC Test Rechnungen"):
		frappe.get_doc(
			{
				"doctype": "Email Account",
				"email_account_name": "TC Test Rechnungen",
				"email_id": "rechnungen@traeger-complete.de",
				"enable_outgoing": 1,
				"smtp_server": "localhost.invalid",
				"smtp_port": 587,
				"no_smtp_authentication": 1,
				"awaiting_password": 0,
			}
		).insert(ignore_permissions=True)
	return kontakt


class TestRechnungslauf(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.kontakt = firma_fuer_e_rechnung()
		frappe.db.commit()
		frappe.local.conf.host_name = "http://frontend:8080"

	def setUp(self):
		# Spätere Testklassen committen (einrichten()); Einstellungen nach jedem Test zurücksetzen
		self.vorher = {f: frappe.db.get_single_value("TC Einstellungen", f) for f in GEAENDERT}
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
				"rechnung_obergrenze": 10000,
				"abweichung_vormonat": 30,
			}
		)
		doc.save()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		sim("/sim/zuruecksetzen", {"anzahl": 0})

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		for feld, wert in self.vorher.items():
			frappe.db.set_single_value("TC Einstellungen", feld, wert)
		sim("/sim/zuruecksetzen")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	# --- Hilfen ---

	def _traeger(self, kurz, beginn="2027-03-01", laufzeit="Monat"):
		k = _kunde(f"Testträger Lauf {kurz} {frappe.generate_hash(length=5)}").name
		name = abo.abo_anlegen(k, "Premium", laufzeit, beginn)
		ausfuehren(produkt.mandant_anlegen(k, f"lauf-{kurz}", "premium", "manuell", "Eva Test", f"eva@lauf-{kurz}.invalid"))
		return k, name, produkt.kundennummer(k)

	def _monat(self, name, nummer, monat, zeilen, nachtraege=()):
		"""Nutzung vorgeben, Entwurf erzeugen, Zeilen anhängen. Gibt (Rechnung, Lauf) zurück."""
		sim(
			"/sim/nutzung",
			{
				"kundennummer": nummer,
				"monat": monat,
				"zeilen": [{"standort_id": "st1", "standort_name": "Standort 1", "paket": "premium", "ue": u} for u in zeilen],
				"nachtraege": [
					{"standort_id": "st1", "standort_name": "Standort 1", "paket": "premium", "ue": u, "leistungsmonat": m}
					for u, m in nachtraege
				],
			},
		)
		ende = frappe.utils.get_last_day(abrechnung.monatsanfang(monat))
		frappe.get_doc("Subscription", name).process(posting_date=ende)
		rechnung = frappe.db.get_value(
			"Sales Invoice", {"subscription": name, "from_date": abrechnung.monatsanfang(monat), "docstatus": 0, "is_return": 0}, "name"
		)
		abrechnung.zeilen_anhaengen(rechnung)
		return rechnung, f"{name}-{monat}"

	def _nr(self, lauf):
		"""Nummer der Rechnung im Lauf: der Entwurf bekommt erst beim Buchen seine RE-Nummer."""
		return frappe.db.get_value("TC Rechnungslauf", lauf, "rechnung")

	def _mails(self, rechnung):
		return frappe.db.count("Email Queue", {"reference_doctype": "Sales Invoice", "reference_name": rechnung})

	def _schritt(self, lauf):
		return frappe.db.get_value("TC Rechnungslauf", lauf, "schritt")

	# --- Ablauf ---

	def test_ohne_befund_gebucht_versendet_und_archiviert(self):
		k, name, nummer = self._traeger("gruen")
		rechnung, lauf = self._monat(name, nummer, "2027-03", ["12.25", "0.05"])
		self.assertEqual(R.fortsetzen(lauf), R.VERSENDET)
		rechnung = self._nr(lauf)
		self.assertRegex(rechnung, r"^RE-\d{2}-\d{6}$")
		self.assertEqual(frappe.db.get_value("Sales Invoice", rechnung, "docstatus"), 1)
		self.assertEqual(self._mails(rechnung), 1)
		mail = frappe.get_last_doc("Email Queue", filters={"reference_name": rechnung})
		self.assertEqual(mail.sender, "rechnungen@traeger-complete.de")
		self.assertEqual([r.recipient for r in mail.recipients], ["rechnung@example.org"])
		dateien = set(
			frappe.get_all("File", filters={"attached_to_doctype": "Sales Invoice", "attached_to_name": rechnung}, pluck="file_name")
		)
		self.assertTrue(any(d.startswith(rechnung) and d.endswith(".xml") for d in dateien), dateien)
		self.assertTrue(any(d.startswith(rechnung) and d.endswith(".pdf") for d in dateien), dateien)
		# Ein zweiter Durchlauf verschickt nichts doppelt
		self.assertEqual(R.fortsetzen(lauf), R.VERSENDET)
		self.assertEqual(self._mails(rechnung), 1)

	def test_erster_monat_ohne_versand_wartet_auf_freigabe(self):
		frappe.db.set_single_value("TC Einstellungen", "versand_aktiv", 0)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		k, name, nummer = self._traeger("freigabe")
		rechnung, lauf = self._monat(name, nummer, "2027-03", ["3.00"])
		self.assertEqual(R.fortsetzen(lauf), R.WARTET)
		self.assertEqual(frappe.db.get_value("Sales Invoice", rechnung, "docstatus"), 0)
		self.assertEqual(self._mails(rechnung), 0)
		frappe.set_user(person("buha", "TC Buchhaltung"))
		with self.assertRaises(frappe.PermissionError):
			R.freigeben(lauf)
		gf = person("gf", "TC Geschäftsführung")
		frappe.set_user(gf)
		self.assertEqual(R.freigeben(lauf), R.VERSENDET)
		frappe.set_user("Administrator")
		rechnung = self._nr(lauf)
		self.assertEqual(frappe.db.get_value("TC Rechnungslauf", lauf, "freigegeben_von"), gf)
		self.assertEqual(self._mails(rechnung), 1)

	def test_ausnahme_bleibt_entwurf_und_steht_in_der_liste(self):
		frappe.db.set_single_value("TC Einstellungen", "rechnung_obergrenze", 1)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		k, name, nummer = self._traeger("ausnahme")
		rechnung, lauf = self._monat(name, nummer, "2027-03", ["100.00"])
		self.assertEqual(R.fortsetzen(lauf), R.AUSNAHME)
		self.assertEqual(frappe.db.get_value("Sales Invoice", rechnung, "docstatus"), 0)
		self.assertIn("Obergrenze", frappe.db.get_value("TC Rechnungslauf", lauf, "befunde"))
		self.assertIn(lauf, frappe.get_all("TC Rechnungslauf", filters={"schritt": R.AUSNAHME}, pluck="name"))
		self.assertEqual(self._mails(rechnung), 0)

	def test_abbruch_und_neustart_erzeugen_nichts_doppelt(self):
		k, name, nummer = self._traeger("abbruch")
		rechnung, lauf = self._monat(name, nummer, "2027-03", ["2.00"])
		with patch.object(R, "versenden", side_effect=RuntimeError("Abbruch")):
			self.assertEqual(R.alle_fortsetzen().get("Fehler"), 1)
		self.assertEqual(self._schritt(lauf), R.ERGAENZT)
		self.assertEqual(frappe.db.get_value("Sales Invoice", rechnung, "docstatus"), 0)
		self.assertEqual(self._mails(rechnung), 0)
		R.alle_fortsetzen()
		R.alle_fortsetzen()
		self.assertEqual(self._schritt(lauf), R.VERSENDET)
		rechnung = self._nr(lauf)
		self.assertEqual(self._mails(rechnung), 1)
		self.assertEqual(frappe.db.count("Sales Invoice", {"subscription": name, "docstatus": 1}), 1)

	def test_rechnung_ueber_null_euro_wird_nicht_verschickt(self):
		k, name, nummer = self._traeger("null")
		rechnung, lauf = self._monat(name, nummer, "2027-03", ["0.00"])
		self.assertEqual(R.fortsetzen(lauf), R.KEIN_VERSAND)
		rechnung = self._nr(lauf)
		self.assertEqual(frappe.db.get_value("Sales Invoice", rechnung, "docstatus"), 1)
		self.assertEqual(self._mails(rechnung), 0)

	def test_gutschrift_statt_negativer_rechnung(self):
		k, name, nummer = self._traeger("gutschrift", beginn="2027-02-01")
		februar, lauf_feb = self._monat(name, nummer, "2027-02", ["10.00"])
		self.assertEqual(R.fortsetzen(lauf_feb), R.VERSENDET)
		februar = self._nr(lauf_feb)
		maerz, lauf = self._monat(name, nummer, "2027-03", ["0.50"], [("-5.00", "2027-02")])
		self.assertEqual(R.fortsetzen(lauf), R.VERSENDET, frappe.db.get_value("TC Rechnungslauf", lauf, "befunde"))
		gutschriften = frappe.db.get_value("TC Rechnungslauf", lauf, "gutschriften").split()
		self.assertEqual(len(gutschriften), 1)
		self.assertRegex(gutschriften[0], r"^RK-\d{2}-\d{6}$")
		gs = frappe.get_doc("Sales Invoice", gutschriften[0])
		preis = abrechnung.listenpreis("UE-PREMIUM", "Standard Selling")
		self.assertEqual((gs.is_return, gs.return_against, gs.docstatus), (1, februar, 1))
		self.assertEqual(abrechnung.cent(gs.net_total), abrechnung.zeilenbetrag("-5.00", preis))
		m = frappe.get_doc("Sales Invoice", self._nr(lauf))
		self.assertEqual(m.docstatus, 1)
		self.assertGreaterEqual(m.grand_total, 0)
		self.assertEqual(abrechnung.cent(m.net_total), abrechnung.zeilenbetrag("0.50", preis))

	def test_gutschrift_ab_schwelle_wartet_auf_freigabe(self):
		"""Plan, Rollen: Freigabe „Gutschrift ab Schwelle“ durch die Geschäftsführung, auch im Monatslauf."""
		k, name, nummer = self._traeger("schwelle", beginn="2027-02-01")
		februar, lauf_feb = self._monat(name, nummer, "2027-02", ["10.00"])
		self.assertEqual(R.fortsetzen(lauf_feb), R.VERSENDET)
		frappe.db.set_single_value("TC Einstellungen", "gutschrift_freigabe_ab", 1)  # 5 UE × 0,30 € = 1,50 € netto
		maerz, lauf = self._monat(name, nummer, "2027-03", ["0.50"], [("-5.00", "2027-02")])
		self.assertEqual(R.fortsetzen(lauf), R.AUSNAHME)
		self.assertIn("Rechnungskorrektur", frappe.db.get_value("TC Rechnungslauf", lauf, "befunde"))
		self.assertEqual(frappe.db.get_value("Sales Invoice", maerz, "docstatus"), 0)
		frappe.set_user(person("lauf-gf", "TC Geschäftsführung"))
		R.freigeben(lauf)
		frappe.set_user("Administrator")
		korrektur = frappe.db.get_value("TC Rechnungslauf", lauf, "gutschriften").split()[0]
		self.assertEqual(frappe.db.get_value("Sales Invoice", korrektur, ["is_return", "docstatus"]), (1, 1))

	# --- Jede Prüfregel grün und rot ---

	def test_regeln_gruen_und_rot(self):
		k, name, nummer = self._traeger("regeln")
		rechnung, lauf = self._monat(name, nummer, "2027-03", ["12.25", "7.33"])
		doc = frappe.get_doc("Sales Invoice", rechnung)
		a = frappe.get_doc("Subscription", name)
		for regel in R.REGELN:
			self.assertIsNone(regel(doc, a), regel.__name__)

		def rot(regel, aendern):
			kopie = frappe.get_doc("Sales Invoice", rechnung)
			aendern(kopie)
			self.assertTrue(regel(kopie, a), regel.__name__)

		rot(R.regel_meldung_vorhanden, lambda d: d.set("tc_nutzungsmeldung", None))

		def mehr(d):
			z = R._ue_zeilen(d)[0]
			z.qty += 1
			z.amount += z.rate

		rot(R.regel_summe_wie_meldung, mehr)
		rot(R.regel_preise_wie_preisliste, lambda d: setattr(R._ue_zeilen(d)[0], "price_list_rate", 0.31))
		rot(R.regel_preise_wie_preisliste, lambda d: setattr(R._ue_zeilen(d)[0], "discount_percentage", 5))
		rot(R.regel_betrag, lambda d: d.set("grand_total", -0.01))
		rot(R.regel_betrag, lambda d: d.set("grand_total", 10000.01))
		rot(R.regel_e_rechnung, lambda d: d.set("einvoice_is_correct", 0))

		# Zweite Rechnung für denselben Zeitraum
		zweite = frappe.copy_doc(doc)
		zweite.tc_nutzungsmeldung = None
		zweite.insert(ignore_permissions=True)
		self.assertIsNone(R.regel_kein_zweiter_zeitraum(zweite, a))
		self.assertEqual(R.fortsetzen(lauf), R.VERSENDET)
		self.assertTrue(R.regel_kein_zweiter_zeitraum(zweite, a))

	def test_abweichung_zum_vormonat_erst_ab_dem_dritten_monat(self):
		k, name, nummer = self._traeger("abweichung", beginn="2027-01-01")
		_r, lauf = self._monat(name, nummer, "2027-01", ["10.00"])
		self.assertEqual(R.fortsetzen(lauf), R.VERSENDET)
		# Zweiter Monat: dreifach, aber noch ohne Prüfung
		_r, lauf = self._monat(name, nummer, "2027-02", ["30.00"])
		self.assertEqual(R.fortsetzen(lauf), R.VERSENDET)
		# Dritter Monat: +5 % ist grün
		_r, lauf = self._monat(name, nummer, "2027-03", ["31.50"])
		self.assertEqual(R.fortsetzen(lauf), R.VERSENDET)
		# Vierter Monat: dreifach ist rot
		rechnung, lauf = self._monat(name, nummer, "2027-04", ["94.50"])
		self.assertEqual(R.fortsetzen(lauf), R.AUSNAHME)
		self.assertIn("Vormonat", frappe.db.get_value("TC Rechnungslauf", lauf, "befunde"))
