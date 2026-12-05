import json
import os
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime

from tc_backoffice import produkt
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_vertrieb import deal, vertrag_felder

SIM = "http://produkt-sim:8099"


def sim(pfad: str, daten: dict | None = None):
	return requests.post(SIM + pfad, json=daten or {}, headers={"Authorization": "Bearer sim-schluessel"}, timeout=10)


def anzahl_mandanten() -> int:
	return sim("/sim/zustand").json()["mandanten"]


def im_produkt(nummer: str) -> bool:
	antwort = requests.get(f"{SIM}/api/betreiber/v1/mandanten/{nummer}", headers={"Authorization": "Bearer sim-schluessel"}, timeout=10)
	return antwort.status_code == 200


def kunde(name: str) -> str:
	return frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_type": "Company"}).insert(ignore_permissions=True).name


def ausfuehren(name: str):
	frappe.db.set_value("TC Produktauftrag", name, "naechster_versuch", now_datetime())
	produkt.auftrag_ausfuehren(name)
	return frappe.get_doc("TC Produktauftrag", name)


class TestProdukt(IntegrationTestCase):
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
		sim("/sim/zuruecksetzen")

	def tearDown(self):
		self.umgebung.stop()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def test_mandant_anlegen(self):
		k = kunde("Testträger Schnittstelle")
		name = produkt.mandant_anlegen(k, "schnitt", "premium", "manuell", "Eva Test", "eva@traeger-schnitt.invalid")
		auftrag = ausfuehren(name)
		self.assertEqual(auftrag.status, "Erledigt")
		nummer = produkt.kundennummer(k)
		self.assertTrue(im_produkt(nummer))
		self.assertTrue(frappe.db.get_value("Customer", k, "tc_mandant_id"))
		self.assertTrue(frappe.db.exists("TC Schnittstellenprotokoll", {"auftrag": name, "status_code": 201}))

	def test_wiederholung_nach_ausfall(self):
		k = kunde("Testträger Störung")
		name = produkt.mandant_anlegen(k, "stoerung", "basic", "manuell", "Eva Test", "eva@traeger-stoer.invalid")
		sim("/sim/stoerung", {"anzahl": 2})
		auftrag = ausfuehren(name)
		self.assertEqual(auftrag.status, "Offen")
		self.assertGreater(auftrag.naechster_versuch, now_datetime())
		self.assertIn("503", auftrag.letzter_fehler)
		self.assertEqual(ausfuehren(name).status, "Offen")
		auftrag = ausfuehren(name)
		self.assertEqual(auftrag.status, "Erledigt")
		self.assertEqual(auftrag.versuche, 3)
		self.assertTrue(im_produkt(produkt.kundennummer(k)))

	def test_keine_dublette(self):
		k = kunde("Testträger Doppelt")
		args = (k, "doppelt", "ultra", "azav_pilot", "Eva Test", "eva@traeger-doppelt.invalid")
		vorher = anzahl_mandanten()
		erster = produkt.mandant_anlegen(*args)
		self.assertEqual(produkt.mandant_anlegen(*args), erster)
		ausfuehren(erster)
		zweiter = produkt.mandant_anlegen(*args)
		self.assertNotEqual(zweiter, erster)
		self.assertEqual(ausfuehren(zweiter).status, "Erledigt")
		self.assertEqual(anzahl_mandanten(), vorher + 1)

	def test_abweichende_daten_sind_endgueltig(self):
		k = kunde("Testträger Abweichung")
		ausfuehren(produkt.mandant_anlegen(k, "abweichung", "basic", "manuell", "Eva Test", "eva@traeger-ab.invalid"))
		auftrag = ausfuehren(produkt.mandant_anlegen(k, "anders", "basic", "manuell", "Eva Test", "eva@traeger-ab.invalid"))
		self.assertEqual(auftrag.status, "Fehler")
		self.assertIn("409", auftrag.letzter_fehler)

	def test_falscher_schluessel_ist_nicht_endgueltig(self):
		"""401 und 403 sind kein Fehler des Auftrags: Er wartet und läuft weiter, sobald der Zugang stimmt."""
		frappe.cache.delete_value("tc_produkt_zugang_gemeldet")
		name = produkt.mandant_anlegen(kunde("Testträger Zugang"), "zugang", "basic", "manuell", "Eva Test", "eva@traeger-zugang.invalid")
		with patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "falsch"}), patch("tc_backoffice.produkt._alarm") as alarm:
			auftrag = ausfuehren(name)
			self.assertEqual(auftrag.status, "Offen")
			self.assertIn("401", auftrag.letzter_fehler)
			self.assertEqual(ausfuehren(name).status, "Offen")
			# Die Technik erfährt es sofort, aber nicht je Auftrag und Versuch
			self.assertEqual(alarm.call_count, 1)
		self.assertEqual(ausfuehren(name).status, "Erledigt")
		frappe.cache.delete_value("tc_produkt_zugang_gemeldet")

	def test_anschrift_aus_dem_deal_geht_ans_produkt(self):
		"""Anschrift und Rechtliches vom Deal: an das Produkt (Träger anlegen) und als Rechnungsanschrift an den Kunden."""
		d = deal(organization_name="Testträger Anschrift", email="gf@traeger-anschrift.invalid")
		d.update({"status": "Demo", "tc_einwaende": "x", "tc_wettbewerber": "y", "tc_entscheidungsweg": "z"})
		d.save()
		d.update(
			{
				"status": "Vertrag", **vertrag_felder(), "tc_kurzname": "anschrift",
				"tc_strasse": "Musterstraße 1", "tc_plz": "10115", "tc_ort": "Berlin", "tc_telefon": "030 1234567",
				"tc_traeger_email": "info@traeger-anschrift.invalid",
				"tc_rechtsform": "gGmbH", "tc_registergericht": "Amtsgericht Berlin", "tc_registernummer": "HRB 1",
			}
		)
		d.save()
		d.status = "Gewonnen"
		d.save()
		k = frappe.db.get_value("Customer", {"tc_crm_deal": d.name}, "name")
		name = frappe.db.get_value("TC Produktauftrag", {"kunde": k, "art": "mandant_anlegen"}, "name")
		nutzlast = json.loads(frappe.db.get_value("TC Produktauftrag", name, "nutzlast"))
		self.assertEqual(
			nutzlast["hauptsitz"],
			{"strasse": "Musterstraße 1", "plz": "10115", "ort": "Berlin", "email": "info@traeger-anschrift.invalid", "telefon": "030 1234567"},
		)
		self.assertEqual(nutzlast["rechtliches"], {"rechtsform": "gGmbH", "registergericht": "Amtsgericht Berlin", "registernummer": "HRB 1"})
		self.assertEqual(ausfuehren(name).status, "Erledigt")
		adresse = frappe.db.get_value("Dynamic Link", {"parenttype": "Address", "link_doctype": "Customer", "link_name": k}, "parent")
		self.assertEqual(
			frappe.db.get_value("Address", adresse, ["address_line1", "pincode", "city", "address_type", "email_id"]),
			("Musterstraße 1", "10115", "Berlin", "Billing", "info@traeger-anschrift.invalid"),
		)
		# Wiederholung legt weder Kunde noch Anschrift doppelt an
		produkt.gewonnen(d)
		self.assertEqual(frappe.db.count("Dynamic Link", {"parenttype": "Address", "link_doctype": "Customer", "link_name": k}), 1)

	def test_ohne_anschrift_bleibt_die_nutzlast_wie_bisher(self):
		name = produkt.mandant_anlegen(kunde("Testträger Ohne Anschrift"), "ohne-anschrift", "basic", "manuell", "Eva Test", "eva@traeger-ohne.invalid")
		nutzlast = json.loads(frappe.db.get_value("TC Produktauftrag", name, "nutzlast"))
		self.assertNotIn("hauptsitz", nutzlast)
		self.assertNotIn("rechtliches", nutzlast)
		self.assertEqual(produkt.anschrift_des_deals(frappe._dict(tc_strasse="Musterstraße 1", tc_rechtsform="GmbH")), {})

	def test_ausgeschaltet_bleibt_offen(self):
		frappe.db.set_single_value("TC Einstellungen", "produkt_aktiv", 0)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		name = produkt.mandant_anlegen(kunde("Testträger Aus"), "aus", "basic", "manuell", "Eva Test", "eva@traeger-aus.invalid")
		produkt.auftrag_ausfuehren(name)
		self.assertEqual(frappe.db.get_value("TC Produktauftrag", name, "status"), "Offen")

	def test_ohne_schluessel(self):
		with patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": ""}), patch.dict(frappe.conf, {"tc_produkt_schluessel": None}):
			self.assertRaises(produkt.ProduktFehler, produkt.schluessel)

	def test_protokoll_ohne_inhalte(self):
		name = produkt.mandant_anlegen(kunde("Testträger Protokoll"), "protokoll", "basic", "manuell", "Eva Test", "eva@traeger-prot.invalid")
		ausfuehren(name)
		for eintrag in frappe.get_all("TC Schnittstellenprotokoll", filters={"auftrag": name}, fields=["*"]):
			self.assertNotIn("eva@", json.dumps(eintrag, default=str))

	def test_gewonnen_legt_kunde_und_mandant_einmal_an(self):
		d = deal(organization_name="Testträger Gewonnen", email="gf@traeger-gewonnen.invalid")
		d.update({"status": "Demo", "tc_einwaende": "x", "tc_wettbewerber": "y", "tc_entscheidungsweg": "z"})
		d.save()
		d.update({"status": "Vertrag", **vertrag_felder(), "tc_kurzname": "gewonnen"})
		d.save()
		d.status = "Gewonnen"
		d.save()
		k = frappe.db.get_value("Customer", {"tc_crm_deal": d.name}, "name")
		self.assertTrue(k)
		self.assertTrue(frappe.db.exists("TC Produktauftrag", {"kunde": k, "art": "mandant_anlegen"}))
		produkt.gewonnen(d)
		self.assertEqual(frappe.db.count("Customer", {"tc_crm_deal": d.name}), 1)
		self.assertEqual(frappe.db.count("TC Produktauftrag", {"kunde": k, "art": "mandant_anlegen", "status": "Offen"}), 1)
		self.assertTrue(frappe.db.exists("Contact", {"email_id": "erika@traeger-sued.invalid"}))
