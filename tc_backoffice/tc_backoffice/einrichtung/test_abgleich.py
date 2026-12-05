import os
import time
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import abgleich, produkt
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, kunde, sim


class TestAbgleich(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def setUp(self):
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.produkt_aktiv = 1
		doc.produkt_url = SIM + "/api/betreiber/v1"
		doc.save()
		frappe.db.set_default(abgleich.ZEIGER, "")

	def tearDown(self):
		self.umgebung.stop()
		sim("/sim/zuruecksetzen")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def test_status_am_kunden(self):
		sim("/sim/zuruecksetzen", {"anzahl": 0})
		k = kunde("Testträger Abgleich")
		ausfuehren(produkt.mandant_anlegen(k, "abgleich", "premium", "manuell", "Eva Test", "eva@traeger-abgl.invalid"))
		# Die Anlage schreibt den Status sofort (BO-13); der Abgleich liest ihn und ändert nichts
		self.assertTrue(frappe.db.exists("TC Mandantenstatus", produkt.kundennummer(k)))
		ergebnis = abgleich.abgleichen()
		self.assertEqual((ergebnis["gelesen"], ergebnis["geschrieben"]), (1, 0))
		status = frappe.get_doc("TC Mandantenstatus", produkt.kundennummer(k))
		self.assertEqual(status.kunde, k)
		self.assertEqual(status.paket, "premium")
		self.assertEqual(status.einrichtung_stand, "eingeladen")
		self.assertEqual(status.zustand, "aktiv")

	def test_kein_schreiben_ohne_aenderung(self):
		sim("/sim/zuruecksetzen", {"anzahl": 5})
		self.assertEqual(abgleich.abgleichen()["geschrieben"], 5)
		frappe.db.set_default(abgleich.ZEIGER, "")  # alles noch einmal lesen
		ergebnis = abgleich.abgleichen()
		self.assertEqual(ergebnis["gelesen"], 5)
		self.assertEqual(ergebnis["geschrieben"], 0)

	def test_einrichtungsstand_aendert_sich(self):
		sim("/sim/zuruecksetzen", {"anzahl": 0})
		k = kunde("Testträger Einrichtung")
		ausfuehren(produkt.mandant_anlegen(k, "einrichtung", "basic", "manuell", "Eva Test", "eva@traeger-einr.invalid"))
		abgleich.abgleichen()
		nummer = produkt.kundennummer(k)
		sim("/sim/einrichtung", {"kundennummer": nummer, "einrichtung": {"stand": "abgeschlossen", "erste_ue_am": "2026-12-01"}})
		self.assertTrue(abgleich.einzeln(nummer))
		self.assertEqual(frappe.db.get_value("TC Mandantenstatus", nummer, "einrichtung_stand"), "abgeschlossen")

	def test_tausend_traeger_in_einem_lauf(self):
		sim("/sim/zuruecksetzen", {"anzahl": 1000})
		frappe.db.delete("TC Mandantenstandort", {"parent": ["like", "SIM-%"]})
		frappe.db.delete("TC Mandantenstatus", {"kundennummer": ["like", "SIM-%"]})
		start = time.monotonic()
		ergebnis = abgleich.abgleichen()
		dauer = time.monotonic() - start
		self.assertEqual(ergebnis, {"gelesen": 1000, "geschrieben": 1000})
		self.assertEqual(frappe.db.count("TC Mandantenstatus", {"kundennummer": ["like", "SIM-%"]}), 1000)
		self.assertLess(dauer, 120)
		frappe.db.set_default(abgleich.ZEIGER, "")
		self.assertEqual(abgleich.abgleichen()["geschrieben"], 0)

	def test_vollabgleich_holt_verpasste_aenderung_nach(self):
		"""Der Lauf alle fünf Minuten liest nur Änderungen seit seinem Zeiger. Was er verpasst, holt der tägliche Vollabgleich."""
		sim("/sim/zuruecksetzen", {"anzahl": 3})
		abgleich.abgleichen()
		frappe.db.set_default(abgleich.ZEIGER, "2099-01-01T00:00:00Z")  # Zeiger läuft der Änderung davon
		sim("/sim/einrichtung", {"kundennummer": "SIM-00001", "einrichtung": {"erste_ue_am": "2026-11-15"}})
		self.assertEqual(abgleich.abgleichen()["gelesen"], 0)
		self.assertEqual(abgleich.vollabgleich(), {"gelesen": 3, "geschrieben": 1})
		self.assertEqual(str(frappe.db.get_value("TC Mandantenstatus", "SIM-00001", "erste_ue_am")), "2026-11-15")
		self.assertIn("tc_backoffice.abgleich.vollabgleich", frappe.get_hooks("scheduler_events")["daily"])

	def test_stoerung_meldet_und_bricht_nicht_ab(self):
		sim("/sim/stoerung", {"anzahl": 1})
		self.assertIn("fehler", abgleich.abgleichen())

	def test_tagesstand_einmal_je_tag(self):
		sim("/sim/zuruecksetzen", {"anzahl": 3})
		abgleich.abgleichen()
		abgleich.tagesstand()
		anzahl = frappe.db.count("TC Tagesstand")
		abgleich.tagesstand()
		self.assertEqual(frappe.db.count("TC Tagesstand"), anzahl)
		self.assertGreaterEqual(anzahl, 3)
