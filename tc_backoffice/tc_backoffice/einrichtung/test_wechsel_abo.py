"""BO-10 am Abo (Felder aus BO-07): Paketstände, Paket am Tag, Laufzeitende, Vertragsende."""

import json
import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate

from tc_backoffice import abgleich, abo, produkt, wechsel
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, kunde, sim


class TestWechselAmAbo(IntegrationTestCase):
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
		sim("/sim/zuruecksetzen", {"anzahl": 0})

	def tearDown(self):
		self.umgebung.stop()
		sim("/sim/zuruecksetzen")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def _traeger(self, kurz: str, laufzeit: str):
		k = kunde(f"Testträger Abo {kurz} {frappe.generate_hash(length=5)}")
		name = abo.abo_anlegen(k, "Basic", laufzeit, "2027-01-15")
		auftrag = produkt.mandant_anlegen(k, f"abo-{kurz}", "basic", "manuell", "Eva Test", f"eva@abo-{kurz}.invalid")
		nutzlast = json.loads(frappe.db.get_value("TC Produktauftrag", auftrag, "nutzlast"))
		ausfuehren(auftrag)
		nummer = produkt.kundennummer(k)
		abgleich.einzeln(nummer)
		return k, name, nummer, nutzlast

	def _staende(self, name):
		return [(s.paket, str(s.ab), s.vorgemerkt) for s in frappe.get_doc("Subscription", name).tc_paketstaende]

	def test_paket_und_stichtag_aus_dem_produkt_am_abo(self):
		k, name, nummer, nutzlast = self._traeger("jahr", "Jahr")
		ende = str(frappe.db.get_value("Subscription", name, "tc_laufzeitende"))
		nach_ende = add_days(ende, 1)
		heute = nowdate()
		# Der Jahresvertrag bringt sein Laufzeitende in die Anlage mit
		self.assertEqual(nutzlast["laufzeit_ende"], ende)
		self.assertEqual(str(frappe.db.get_value("TC Mandantenstatus", nummer, "laufzeit_ende")), ende)
		self.assertEqual(self._staende(name), [("Basic", heute, 0)])

		# Upgrade gilt ab heute
		ausfuehren(wechsel.paket_wuenschen(name, "Ultra"))
		self.assertEqual(frappe.db.get_value("Subscription", name, "tc_paket"), "Ultra")
		self.assertEqual(wechsel.paket_am(name, heute), "Ultra")

		# Downgrade im Jahresvertrag: vorgemerkt für den Tag nach dem Laufzeitende
		ausfuehren(wechsel.paket_wuenschen(name, "Basic"))
		self.assertEqual(self._staende(name)[-1], ("Basic", nach_ende, 1))
		self.assertEqual(frappe.db.get_value("Subscription", name, "tc_paket"), "Ultra")
		self.assertEqual(wechsel.paket_am(name, ende), "Ultra")
		self.assertEqual(wechsel.paket_am(name, nach_ende), "Basic")

		# Wunsch zurückgenommen: der künftige Stand verschwindet, die vergangenen bleiben
		ausfuehren(wechsel.paket_wuenschen(name, "Ultra"))
		self.assertEqual([s[0] for s in self._staende(name)], ["Basic", "Ultra"])
		self.assertEqual(wechsel.paket_am(name, nach_ende), "Ultra")

	def test_neben_abo_folgt_dem_haupt_abo(self):
		k, name, nummer, _ = self._traeger("neben", "Monat")
		neben = frappe.get_doc(
			{
				"doctype": "Subscription",
				"party_type": "Customer",
				"party": k,
				"company": frappe.db.get_value("Subscription", name, "company"),
				"tc_abo_art": abo.NEBEN,
				"tc_haupt_abo": name,
				"tc_vertragsbeginn": "2027-01-15",
				"plans": [{"plan": abo.PLAN_PLATZHALTER, "qty": 1}],
			}
		).insert(ignore_permissions=True)
		ausfuehren(wechsel.paket_wuenschen(neben.name, "Premium"))
		self.assertEqual(frappe.db.get_value("Subscription", neben.name, "tc_paket"), "Premium")
		self.assertEqual(wechsel.paket_am(neben.name, nowdate()), "Premium")

	def test_laufzeitende_geht_ans_produkt(self):
		k, name, nummer, nutzlast = self._traeger("wechsel", "Monat")
		self.assertNotIn("laufzeit_ende", nutzlast)
		doc = frappe.get_doc("Subscription", name)
		doc.tc_laufzeit = abo.JAHR
		doc.save(ignore_permissions=True)
		ende = str(getdate(doc.tc_laufzeitende))
		auftrag = frappe.get_value("TC Produktauftrag", {"kundennummer": nummer, "art": "laufzeit", "status": "Offen"}, "name")
		self.assertTrue(auftrag)
		ausfuehren(auftrag)
		self.assertEqual(str(frappe.db.get_value("TC Mandantenstatus", nummer, "laufzeit_ende")), ende)
		# Speichern ohne Änderung schickt nichts
		frappe.get_doc("Subscription", name).save(ignore_permissions=True)
		self.assertFalse(frappe.db.exists("TC Produktauftrag", {"kundennummer": nummer, "art": "laufzeit", "status": "Offen"}))
		# Verlängerung ohne Speichern des Abos (wie der Planer in BO-07) holt der stündliche Abgleich nach
		neu = add_days(ende, 365)
		frappe.db.set_value("Subscription", name, "tc_laufzeitende", neu)
		wechsel.laufzeiten_abgleichen()
		auftrag = frappe.get_value("TC Produktauftrag", {"kundennummer": nummer, "art": "laufzeit", "status": "Offen"}, "name")
		ausfuehren(auftrag)
		self.assertEqual(str(frappe.db.get_value("TC Mandantenstatus", nummer, "laufzeit_ende")), neu)
		wechsel.laufzeiten_abgleichen()
		self.assertFalse(frappe.db.exists("TC Produktauftrag", {"kundennummer": nummer, "art": "laufzeit", "status": "Offen"}))

	def test_vertragsende_setzt_nur_lesen_einmal(self):
		k, name, nummer, _ = self._traeger("ende", "Monat")
		frappe.db.set_value("Subscription", name, "tc_kuendigung_zum", nowdate())
		wechsel.vertragsende_pruefen()
		self.assertFalse(frappe.db.exists("TC Einschraenkung", {"kunde": k}))  # am letzten Vertragstag noch nicht
		frappe.db.set_value("Subscription", name, "tc_kuendigung_zum", add_days(nowdate(), -1))
		wechsel.vertragsende_pruefen()
		auftrag = frappe.get_value("TC Produktauftrag", {"kundennummer": nummer, "art": "einschraenkung", "status": "Offen"}, "name")
		ausfuehren(auftrag)
		status = frappe.get_doc("TC Mandantenstatus", nummer)
		self.assertEqual((status.zustand, status.grund), ("nur_lesen", "vertragsende"))
		wechsel.vertragsende_pruefen()
		self.assertEqual(frappe.db.count("TC Einschraenkung", {"kunde": k}), 1)
