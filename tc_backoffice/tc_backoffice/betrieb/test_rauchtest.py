import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice.betrieb import rauchtest
from tc_backoffice.einrichtung import einrichten


class TestRauchtest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def test_nur_lesen_legt_nichts_an(self):
		vorher = {dt: frappe.db.count(dt) for dt in ("Customer", "Sales Invoice", "HD Ticket")}
		ergebnis = rauchtest.ausfuehren(schreiben=0)
		self.assertNotIn("Rechnung anlegen", ergebnis)
		self.assertEqual(vorher, {dt: frappe.db.count(dt) for dt in vorher})

	def test_schreiben_nimmt_alles_zurueck(self):
		vorher = {dt: frappe.db.count(dt) for dt in ("Customer", "Sales Invoice", "HD Ticket", "GL Entry")}
		ergebnis = rauchtest.ausfuehren(schreiben=1)
		# 1000 UE zu 0,20 € netto, Cent-genau
		self.assertEqual(ergebnis["Rechnung anlegen"], "Sales Invoice netto 200.00")
		self.assertEqual(ergebnis["Ticket anlegen"], "ok")
		self.assertEqual(vorher, {dt: frappe.db.count(dt) for dt in vorher})

	def test_fehler_bricht_ab(self):
		alt = rauchtest.PFLICHT_APPS
		rauchtest.PFLICHT_APPS = (*alt, "gibt_es_nicht")
		try:
			with self.assertRaises(rauchtest.RauchtestFehler):
				rauchtest.ausfuehren(schreiben=0)
		finally:
			rauchtest.PFLICHT_APPS = alt
