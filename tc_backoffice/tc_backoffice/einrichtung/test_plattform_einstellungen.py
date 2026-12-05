"""Plattform-Einstellungen (Regeln für Pakete, gesperrte E-Mail-Domains, Wetter, Vorlauf der Aktualisierung) gegen den Simulator."""

import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import plattform, plattform_einstellungen
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_plattform import alle_ausfuehren, produkt
from tc_backoffice.einrichtung.test_produkt import SIM, sim
from tc_backoffice.einrichtung.test_rechte import darf, person

DT = "TC Plattform Einstellungen"


def maske():
	return frappe.get_single(DT)


class TestPlattformEinstellungen(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.technik = person("technik", "TC Technik und Betrieb")
		cls.vertrieb = person("ae", "TC Vertrieb (AE)")

	def setUp(self):
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.produkt_aktiv = 1
		doc.produkt_url = SIM + "/api/betreiber/v1"
		doc.save()
		sim("/sim/zuruecksetzen")
		frappe.db.set_value("TC Produktauftrag", {"art": "einstellung", "status": "Offen"}, "status", "Abgebrochen")
		plattform.abholen("einstellungen")

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def test_vorgaben_wie_in_der_plattform(self):
		m = maske()
		self.assertEqual(m.paketwechsel_ab, "Ab jedem Tag ab heute")
		self.assertEqual([z.domain for z in m.domains], ["azav-pilot.de"])
		self.assertEqual((m.wetter, m.wetter_hinweis), ("Aus", "Es gilt die Voreinstellung (aus)."))
		self.assertEqual(m.vorlauf_stunden, 24)
		self.assertEqual(m.uebergabe, "Im Produkt")

	def test_vorlauf_der_ankuendigung(self):
		m = maske()
		m.vorlauf_stunden = 72
		m.save()
		[auftrag] = alle_ausfuehren("einstellung")
		self.assertEqual((auftrag.status, auftrag.kundennummer), ("Erledigt", "platform.maintenance_lead_hours"))
		self.assertEqual(produkt("GET", "/einstellungen/platform.maintenance_lead_hours")["wert"], 72)
		for falsch in (0, 169):
			m = maske()
			m.vorlauf_stunden = falsch
			with self.assertRaises(frappe.ValidationError) as fall:
				m.save()
			self.assertIn("Bitte ganze Stunden von 1 bis 168 angeben.", str(fall.exception))

	def test_wetter_einschalten(self):
		m = maske()
		m.wetter = "An"
		m.save()
		[auftrag] = alle_ausfuehren("einstellung")
		self.assertEqual((auftrag.status, auftrag.kundennummer), ("Erledigt", "startseite.wetter"))
		self.assertEqual(produkt("GET", "/einstellungen/startseite.wetter")["wert"], True)
		m = maske()
		self.assertEqual(m.uebergabe, "Im Produkt")
		self.assertTrue(m.wetter_hinweis.startswith("Zuletzt geändert am "))

	def test_nur_geaenderte_einstellungen_gehen_ans_produkt(self):
		m = maske()
		m.paketwechsel_ab = "Nur ab einem Monatsersten"
		m.append("domains", {"domain": " @Beispiel.DE. "})
		m.save()
		auftraege = alle_ausfuehren("einstellung")
		self.assertEqual(sorted(a.kundennummer for a in auftraege), ["mail.blocked_domains", "plans.change_on"])
		self.assertEqual(produkt("GET", "/einstellungen/plans.change_on")["wert"], "month_start")
		self.assertEqual(produkt("GET", "/einstellungen/mail.blocked_domains")["wert"], ["azav-pilot.de", "beispiel.de"])
		self.assertEqual(produkt("GET", "/einstellungen/startseite.wetter")["stand"], 0)

	def test_lesen_ohne_neues_laesst_die_maske_unberuehrt(self):
		plattform_einstellungen.abholen()
		vorher = maske().modified
		self.assertFalse(plattform_einstellungen.abholen())
		self.assertEqual(maske().modified, vorher)

	def test_domain_pruefen(self):
		m = maske()
		m.append("domains", {"domain": "keine-domain"})
		with self.assertRaisesRegex(frappe.ValidationError, "Bitte eine Domain wie „beispiel.de“ angeben."):
			m.save()
		m = maske()
		m.append("domains", {"domain": "AZAV-pilot.de"})
		with self.assertRaisesRegex(frappe.ValidationError, "Diese Domain ist schon gesperrt."):
			m.save()
		m = maske()
		m.set("domains", [{"domain": f"d{i}.de"} for i in range(51)])
		self.assertRaises(frappe.ValidationError, m.save)

	def test_konflikt_mit_aenderung_in_der_plattform(self):
		produkt("PUT", "/einstellungen/startseite.wetter", {"wert": True, "stand": 0})
		m = maske()
		m.paketwechsel_ab = "Nur ab einem Monatsersten"
		m.save()
		frappe.db.set_single_value(DT, "staende", '{"plans.change_on": 7}')
		[auftrag] = alle_ausfuehren("einstellung")
		self.assertEqual(auftrag.status, "Fehler")
		self.assertIn("stand_veraltet", auftrag.letzter_fehler)
		self.assertEqual(maske().uebergabe, "Fehler")
		plattform.abholen("einstellungen")
		m = maske()
		self.assertEqual((m.wetter, m.paketwechsel_ab), ("An", "Ab jedem Tag ab heute"))

	def test_lesen_ueberschreibt_offene_aenderung_nicht(self):
		m = maske()
		m.wetter = "An"
		m.save()
		self.assertFalse(plattform_einstellungen.uebernehmen("startseite.wetter", produkt("GET", "/einstellungen/startseite.wetter")))
		self.assertEqual(maske().wetter, "An")
		alle_ausfuehren("einstellung")

	def test_rechte(self):
		self.assertTrue(darf(self.technik, DT, "write"))
		self.assertFalse(darf(self.vertrieb, DT, "read"))
