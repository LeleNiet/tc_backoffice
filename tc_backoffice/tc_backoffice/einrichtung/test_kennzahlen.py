"""Kennzahlen der Startseite: Geld Cent-genau aus gebuchten Rechnungen, Rechte je Kachel."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_months, date_diff, flt, get_first_day, getdate, nowdate

from tc_backoffice.einrichtung import einrichten, kennzahlen
from tc_backoffice.einrichtung.test_mahnung import rechnung
from tc_backoffice.einrichtung.test_produkt import kunde
from tc_backoffice.einrichtung.test_rechte import person


class TestKennzahlen(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.kunde = kunde("Kennzahlen Testträger")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_umsatz_monat_und_vormonat_netto(self):
		vorher = kennzahlen.umsatz()
		rechnung(self.kunde, tage_zurueck=0, menge=1234, preis=0.21)
		mitte_vormonat = add_months(get_first_day(nowdate()), -1).replace(day=15)
		rechnung(self.kunde, tage_zurueck=date_diff(nowdate(), mitte_vormonat), menge=1000, preis=0.3)
		nachher = kennzahlen.umsatz()
		self.assertEqual(flt(nachher["monat"] - vorher["monat"], 2), 259.14)
		self.assertEqual(flt(nachher["vormonat"] - vorher["vormonat"], 2), 300.00)

	def test_offen_und_ueberfaellig(self):
		vorher = kennzahlen.offen()
		alt = rechnung(self.kunde, tage_zurueck=60, menge=100, preis=0.21)
		neu = rechnung(self.kunde, tage_zurueck=0, menge=100, preis=0.21)
		nachher = kennzahlen.offen()
		self.assertEqual(flt(nachher["offen"] - vorher["offen"], 2), flt(alt.outstanding_amount + neu.outstanding_amount, 2))
		erwartet = sum(si.outstanding_amount for si in (alt, neu) if getdate(si.due_date) < getdate(nowdate()))
		self.assertTrue(getdate(alt.due_date) < getdate(nowdate()))
		self.assertEqual(flt(nachher["ueberfaellig"] - vorher["ueberfaellig"], 2), flt(erwartet, 2))

	def test_kacheln_nur_mit_leserecht(self):
		titel = [k["titel"] for k in kennzahlen.werte()]
		self.assertEqual(titel, ["Aktive Träger", "Umsatz im Monat", "Offene Beträge", "Zu erledigen"])
		frappe.set_user(person("kz-ohne-rolle"))
		self.assertEqual(kennzahlen.werte(), [])
