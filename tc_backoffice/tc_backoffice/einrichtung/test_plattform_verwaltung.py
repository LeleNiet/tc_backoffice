"""Plattform-Steuerung in App Control (KI-Seiten und Nutzung) gegen den Simulator."""

import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import abgleich, plattform_verwaltung
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, sim
from tc_backoffice.einrichtung.test_rechte import person

KN = "SIM-00001"


class TestPlattformVerwaltung(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.technik = person("technik", "TC Technik und Betrieb")
		cls.vertrieb = person("ae", "TC Vertrieb (AE)")

	def setUp(self):
		frappe.set_user("Administrator")
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.produkt_aktiv = 1
		doc.produkt_url = SIM + "/api/betreiber/v1"
		doc.save()
		sim("/sim/zuruecksetzen")
		abgleich.einzeln(KN)

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def test_rechte(self):
		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			plattform_verwaltung.ki_uebersicht()
		with self.assertRaises(frappe.PermissionError):
			plattform_verwaltung.nutzung()
		frappe.set_user(self.technik)
		self.assertTrue(plattform_verwaltung.ki_uebersicht()["je_traeger"])

	def test_entfernte_seiten_fehlen(self):
		"""Löschprobelauf, Betreiberkonten und Trägerakte gehören nicht mehr zu App Control (Frappe und CRM regeln das)."""
		for seite in ("tc-traeger", "tc-loeschprobelauf", "tc-betreiber"):
			self.assertFalse(frappe.db.exists("Page", seite), seite)
		for name in ("loeschprobelauf", "betreiber", "betreiber_deaktivieren"):
			self.assertFalse(hasattr(plattform_verwaltung, name), name)

	# --- KI ----------------------------------------------------------------------------------

	def test_ki_uebersicht(self):
		d = plattform_verwaltung.ki_uebersicht()
		self.assertEqual(d["traeger_gesamt"], 3)
		self.assertEqual(len(d["verlauf"]), 14)
		self.assertEqual(sum(z["anfragen"] for z in d["je_traeger"]), d["summe"]["anfragen"])

	def test_ki_einstellungen_mit_echtem_text(self):
		# Ohne vorheriges Abholen: die Seite liest den Stand selbst (frische Site zeigte sonst ein leeres Feld).
		frappe.db.set_single_value("TC KI Einstellungen", "aktueller_text", "")
		d = plattform_verwaltung.ki_einstellungen()
		self.assertIn("Du bist Smart", d["werte"]["aktueller_text"])
		self.assertTrue(d["fassungen"], "Fassung 1 aus dem Produkt fehlt")
		self.assertTrue(d["darf_pflegen"])

	def test_meldungen_und_rueckmeldungen(self):
		offen = [m for m in plattform_verwaltung.ki_meldungen() if not m["erledigt"]]
		plattform_verwaltung.ki_meldung_erledigen(offen[0]["id"])
		self.assertTrue(next(m for m in plattform_verwaltung.ki_meldungen() if m["id"] == offen[0]["id"])["erledigt"])
		r = plattform_verwaltung.rueckmeldungen()["eintraege"][0]
		neu = plattform_verwaltung.rueckmeldung_speichern(r["id"], r["version"], "ANGENOMMEN", prioritaet=2)
		self.assertEqual((neu["zustand"], neu["prioritaet"]), ("ANGENOMMEN", 2))
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_speichern(r["id"], r["version"], "ERLEDIGT")
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_speichern(r["id"], neu["version"], "ABGELEHNT")
		paket = plattform_verwaltung.rueckmeldungen_paket([r["id"]])
		self.assertEqual(paket["anzahl"], 1)
		plattform_verwaltung.rueckmeldung_loeschen(r["id"], "Doppelt erfasst")
		self.assertNotIn(r["id"], [x["id"] for x in plattform_verwaltung.rueckmeldungen()["eintraege"]])

	# --- Nutzung ---------------------------------------------------------------------------

	def test_nutzung(self):
		d = plattform_verwaltung.nutzung()
		self.assertEqual(d["summe"]["traeger"], len(d["zeilen"]))
		self.assertGreater(d["summe"]["mitarbeitende"], 0)
