"""Leiste links und Namen in App Control: geordnet, ohne „TC“."""

import frappe
from frappe.boot import get_module_sidebars
from frappe.tests import IntegrationTestCase

from tc_backoffice.einrichtung import oberflaeche


class TestLeiste(IntegrationTestCase):
	def test_gruppen_in_der_leiste(self):
		frappe.set_user("Administrator")
		leiste = get_module_sidebars()["Traeger Complete"]
		gruppen = [i["label"] for i in leiste["items"] if i["type"] == "Section Break"]
		self.assertEqual(gruppen, ["Produkt", "Kunden und Verträge", "Abrechnung", "Bank und Belege", "Team", "Technik"])
		self.assertFalse([i["label"] for i in leiste["items"] if i["label"].startswith("TC ")])

	def test_namen_ohne_tc(self):
		oberflaeche.einrichten()
		frappe.local.lang = "de"
		self.assertEqual(frappe._("TC Beleg"), "Belege")
		self.assertEqual(frappe._("TC Schnittstellenprotokoll"), "Schnittstellenprotokoll")


class TestStartseite(IntegrationTestCase):
	def test_kennzahlen_und_uebersicht(self):
		oberflaeche.startseite()
		ws = frappe.get_doc("Workspace", "Traeger Complete")
		self.assertEqual([k.number_card_name for k in ws.number_cards], ["Aktive Mandanten", "Offene Rechnungen", "Belege zur Freigabe", "Aufträge mit Fehler"])
		block = frappe.get_doc("Custom HTML Block", oberflaeche.STARTSEITE)
		self.assertFalse(block.private)
		for gruppe in ("Produkt", "Kunden und Verträge", "Abrechnung", "Bank und Belege", "Team", "Technik"):
			self.assertIn(f"<h2>{gruppe}</h2>", block.html)
		self.assertIn('href="/app/tc-pakete"', block.html)
		# Wiederholbar: zweiter Lauf ändert nichts
		vorher = block.modified
		oberflaeche.startseite()
		self.assertEqual(frappe.db.get_value("Custom HTML Block", oberflaeche.STARTSEITE, "modified"), vorher)
