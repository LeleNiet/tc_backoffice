"""Lohnbericht an den Steuerberater: Stunden, Urlaub, Krankheit je Person und Monat."""

from decimal import Decimal

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import lohnbericht
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.apps import FEIERTAGE
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.einrichtung.test_mahnung import postausgang

FELDER = ("lohnbericht_aktiv", "lohnbericht_empfaenger", "lohnbericht_tag", "lohnbericht_zuletzt")


def roh(doc: dict) -> str:
	"""Eintrag ohne Prüfungen der fremden App anlegen (nur Testdaten)."""
	d = frappe.get_doc(doc)
	d.name = frappe.generate_hash(length=12)
	d.db_insert()
	return d.name


class TestLohnbericht(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.ma = frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": "Test",
				"last_name": f"Lohn {frappe.generate_hash(length=5)}",
				"gender": "Female",
				"date_of_birth": "1990-01-01",
				"date_of_joining": "2026-01-01",
				"company": firma(),
				"status": "Active",
				"holiday_list": FEIERTAGE,
			}
		).insert(ignore_permissions=True).name
		for datum, sekunden, status in (
			("2027-03-01", 16200, 1),
			("2027-03-02", 28800, 1),
			("2027-03-03", 3600, 0),  # Entwurf zählt nicht
			("2027-04-01", 3600, 1),  # anderer Monat
		):
			roh({"doctype": "Working Time", "employee": cls.ma, "date": datum, "working_time": sekunden, "docstatus": status})
		for art, von, bis, halb in (
			("Urlaub", "2027-03-29", "2027-04-02", 0),  # Ostermontag 29.3. ist Feiertag
			("Krankheit", "2027-03-10", "2027-03-10", 1),
		):
			roh(
				{
					"doctype": "Leave Application",
					"employee": cls.ma,
					"leave_type": art,
					"from_date": von,
					"to_date": bis,
					"half_day": halb,
					"status": "Approved",
					"docstatus": 1,
					"company": firma(),
				}
			)
		roh(
			{
				"doctype": "Leave Application", "employee": cls.ma, "leave_type": "Urlaub", "from_date": "2027-03-15",
				"to_date": "2027-03-16", "status": "Rejected", "docstatus": 1, "company": firma(),
			}
		)

	def setUp(self):
		self.vorher = {f: frappe.db.get_single_value("TC Einstellungen", f) for f in FELDER}

	def tearDown(self):
		frappe.db.set_single_value("TC Einstellungen", self.vorher)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def zeile(self, monat="2027-03"):
		return next(z for z in lohnbericht.zeilen(monat) if z["mitarbeiter"] == self.ma)

	def test_stunden_urlaub_krankheit(self):
		z = self.zeile()
		self.assertEqual(z["stunden"], Decimal("12.50"))
		self.assertEqual(z["arbeitstage"], 2)
		self.assertEqual(z["urlaub"], Decimal("2"))
		self.assertEqual(z["krankheit"], Decimal("0.5"))
		self.assertEqual(z["unbezahlt"], Decimal("0"))
		april = self.zeile("2027-04")
		self.assertEqual(april["urlaub"], Decimal("2"))  # 1. und 2. April
		self.assertEqual(april["stunden"], Decimal("1.00"))

	def test_monat_muss_stimmen(self):
		self.assertRaises(frappe.ValidationError, lohnbericht.zeilen, "2027-13")
		self.assertRaises(frappe.ValidationError, lohnbericht.zeilen, "März")

	def test_bericht_und_excel(self):
		from tc_backoffice.traeger_complete.report.tc_lohnbericht.tc_lohnbericht import execute

		spalten, daten = execute({"monat": "2027-03"})
		self.assertTrue(any(d["mitarbeiter"] == self.ma and d["stunden"] == 12.5 for d in daten))
		self.assertTrue(lohnbericht.excel("2027-03").startswith(b"PK"))
		self.assertTrue(frappe.db.exists("Report", "TC Lohnbericht"))

	def test_versand_einmal_je_monat_und_nur_mit_schalter(self):
		postausgang()  # sonst hängt der Test davon ab, ob ein anderer Test vorher ein Mailkonto angelegt hat
		frappe.db.set_single_value(
			"TC Einstellungen",
			{"lohnbericht_aktiv": 0, "lohnbericht_empfaenger": "stb@example.org", "lohnbericht_tag": 3, "lohnbericht_zuletzt": ""},
		)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		self.assertIsNone(lohnbericht.taeglich("2027-04-05"))
		frappe.db.set_single_value("TC Einstellungen", "lohnbericht_aktiv", 1)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		vorher = frappe.db.count("Email Queue Recipient", {"recipient": "stb@example.org"})
		self.assertIsNone(lohnbericht.taeglich("2027-04-02"))  # vor dem Versandtag
		self.assertEqual(lohnbericht.taeglich("2027-04-03"), "2027-03")
		self.assertIsNone(lohnbericht.taeglich("2027-04-04"))  # schon versandt
		self.assertEqual(frappe.db.count("Email Queue Recipient", {"recipient": "stb@example.org"}), vorher + 1)
		self.assertEqual(frappe.db.get_single_value("TC Einstellungen", "lohnbericht_zuletzt"), "2027-03")

	def test_schalter_ab_werk_aus(self):
		feld = frappe.get_meta("TC Einstellungen").get_field("lohnbericht_aktiv")
		self.assertEqual(feld.default, "0")
