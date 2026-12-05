"""BO-22: test-office ist im Desk als „TEST“ gekennzeichnet, die Produktion nicht."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice.einrichtung import oberflaeche


class TestUmgebung(IntegrationTestCase):
	def tearDown(self):
		oberflaeche.einrichten()
		frappe.db.commit()

	def test_testumgebung_traegt_band_und_namen(self):
		with patch.dict(frappe.conf, {"tc_umgebung": "test"}):
			oberflaeche.einrichten()
		self.assertEqual(frappe.db.get_single_value("System Settings", "app_name"), "TEST Träger Complete")
		self.assertEqual(frappe.db.get_single_value("Navbar Settings", "announcement_widget"), oberflaeche.TEST_BAND)
		self.assertEqual(frappe.db.get_single_value("Navbar Settings", "dismissible_announcement_widget"), 0)

	def test_produktion_ohne_band(self):
		with patch.dict(frappe.conf, {"tc_umgebung": "test"}):
			oberflaeche.einrichten()
		oberflaeche.einrichten()
		self.assertEqual(frappe.db.get_single_value("System Settings", "app_name"), "Träger Complete")
		self.assertFalse(frappe.db.get_single_value("Navbar Settings", "announcement_widget"))

	def test_fremdes_band_bleibt(self):
		eigenes = "Wartung am Samstag"
		frappe.db.set_single_value("Navbar Settings", "announcement_widget", eigenes)
		oberflaeche.einrichten()
		self.assertEqual(frappe.db.get_single_value("Navbar Settings", "announcement_widget"), eigenes)
		frappe.db.set_single_value("Navbar Settings", "announcement_widget", "")
