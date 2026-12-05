"""Lücken aus der Prüfung des Plans vom 5.12.2026: Workspace, Einladung, Plattform-Link,
Lastschriftgebühren je Monat, Vertrieb sieht nur eigene Kunden."""

import os
from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from tc_backoffice import eigene_kunden, produkt
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, kunde, sim
from tc_backoffice.einrichtung.test_rechte import person
from tc_backoffice.traeger_complete.report.tc_lastschriftgebuehren import tc_lastschriftgebuehren as bericht


def rechnung(kunde_name: str) -> str:
	si = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"customer": kunde_name,
			"company": firma(),
			"currency": "EUR",
			"items": [{"item_code": "UE-BASIC", "qty": 1, "rate": 0.2}],
		}
	)
	si.flags.ignore_validate = True
	si.insert(ignore_permissions=True, ignore_mandatory=True)
	return si.name


class TestWorkspace(IntegrationTestCase):
	def test_kacheln_aus_dem_plan(self):
		ziele = [s.link_to for s in frappe.get_doc("Workspace", "Traeger Complete").shortcuts]
		# Kurzbefehle wie die Leiste: Fehlt die Leiste in der Datenbank, baut Frappe sie aus den Kurzbefehlen (Mac 5.12.)
		leiste = [i.link_to for i in frappe.get_doc("Sidebar", "Traeger Complete").items if i.type == "Link" and i.link_type != "Workspace"]
		self.assertEqual(ziele, leiste)
		# App Control nur Steuerung des Produkts (Nutzer 5.12. 22:26); Träger, Löschprobelauf, Betreiberkonten nicht mehr
		self.assertEqual(ziele[:6], ["TC Pakete", "tc-nutzung", "TC Neuigkeit", "TC Aktualisierung", "tc-ki", "TC Plattform Einstellungen"])


class TestEinladungUndPlattform(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.support = person("support", "TC Onboarding und Support")
		cls.vertrieb = person("ae", "TC Vertrieb (AE)")

	def setUp(self):
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		self.vorher = {f: frappe.db.get_single_value("TC Einstellungen", f) for f in ("produkt_aktiv", "produkt_url", "plattform_url")}
		frappe.db.set_single_value("TC Einstellungen", {"produkt_aktiv": 1, "produkt_url": SIM + "/api/betreiber/v1"})
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		sim("/sim/zuruecksetzen")

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		frappe.db.set_single_value("TC Einstellungen", self.vorher)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def angelegt(self, name: str) -> str:
		k = kunde(name)
		auftrag = ausfuehren(produkt.mandant_anlegen(k, "t" + frappe.generate_hash(length=7).lower(), "basic", "manuell", "Eva Test", "eva@example.org"))
		self.assertEqual(auftrag.status, "Erledigt")
		return k

	def test_plattform_url_hat_vorgabe(self):
		self.assertIn("{mandant_id}", frappe.db.get_single_value("TC Einstellungen", "plattform_url"))

	def test_einladung_an_korrigierte_adresse(self):
		k = self.angelegt("Testträger Einladung")
		frappe.set_user(self.support)
		name = produkt.einladung_neu_senden(k, "Eva Richtig", "eva.richtig@example.org")
		frappe.set_user("Administrator")
		auftrag = ausfuehren(name)
		self.assertEqual(auftrag.art, "einladung")
		self.assertEqual(auftrag.status, "Erledigt")

	def test_einladung_nicht_fuer_vertrieb_und_nicht_ungueltig(self):
		k = self.angelegt("Testträger Einladung Recht")
		frappe.set_user(self.vertrieb)
		self.assertRaises(frappe.PermissionError, produkt.einladung_neu_senden, k, "Eva", "eva@example.org")
		frappe.set_user(self.support)
		self.assertRaises(frappe.ValidationError, produkt.einladung_neu_senden, k, "Eva", "keine-adresse")

	def test_einladung_angenommen_wird_abgelehnt(self):
		k = self.angelegt("Testträger Angenommen")
		frappe.db.set_value("TC Mandantenstatus", {"kunde": k}, "einladung", "angenommen")
		frappe.set_user(self.support)
		self.assertRaises(frappe.ValidationError, produkt.einladung_neu_senden, k, "Eva", "eva@example.org")

	def test_mandant_oeffnen(self):
		k = self.angelegt("Testträger Plattform")
		frappe.db.set_single_value("TC Einstellungen", "plattform_url", "https://plattform.example.org/plattform/mandanten/{mandant_id}")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		mandant = frappe.db.get_value("Customer", k, "tc_mandant_id")
		self.assertEqual(produkt.plattform_link(k), f"https://plattform.example.org/plattform/mandanten/{mandant}")
		ohne = kunde("Testträger ohne Mandant")
		self.assertIsNone(produkt.plattform_link(ohne))


class TestLastschriftgebuehren(IntegrationTestCase):
	def setUp(self):
		self.vorher = frappe.db.get_single_value("TC Einstellungen", "lastschrift_gebuehr_rueckgabe")
		frappe.db.set_single_value("TC Einstellungen", "lastschrift_gebuehr_rueckgabe", 15)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def tearDown(self):
		frappe.db.set_single_value("TC Einstellungen", "lastschrift_gebuehr_rueckgabe", self.vorher)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def einzug(self, tag, status, betrag, gebuehr):
		doc = frappe.get_doc(
			{"doctype": "TC Lastschrift", "status": status, "einzugstag": tag, "betrag": betrag, "gebuehr": gebuehr}
		)
		doc.flags.ignore_links = True
		doc.insert(ignore_permissions=True, ignore_mandatory=True)

	def test_summen_je_monat_cent_genau(self):
		for status, betrag, gebuehr in (
			("Eingegangen", "80.00", "0.68"),
			("Eingegangen", "133.33", "1.00"),
			("Zurückgegeben", "50.00", "0.50"),
			("Fehlgeschlagen", "10.00", "0.26"),
			("Geplant", "999.00", "5.20"),
		):
			self.einzug("2031-03-10", status, betrag, gebuehr)
		self.einzug("2031-04-02", "Eingegangen", "0.01", "0.20")
		zeilen = {z["monat"]: z for z in bericht.zeilen("2031-03-01", "2031-04-30")}
		maerz = zeilen["2031-03"]
		self.assertEqual(maerz["einzuege"], 4)
		self.assertEqual(maerz["betrag"], Decimal("213.33"))
		self.assertEqual(maerz["gebuehr_einzug"], Decimal("2.44"))
		self.assertEqual(maerz["rueckgaben"], 1)
		self.assertEqual(maerz["gebuehr_rueckgabe"], Decimal("15.00"))
		self.assertEqual(maerz["gebuehr"], Decimal("17.44"))
		self.assertEqual(zeilen["2031-04"]["gebuehr"], Decimal("0.20"))
		spalten, daten = bericht.execute({"von": "2031-03-01", "bis": "2031-04-30"})
		self.assertEqual(len(daten), 2)
		self.assertTrue(frappe.db.exists("Report", "TC Lastschriftgebuehren"))


class TestEigeneKunden(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.ae1 = person("ae", "TC Vertrieb (AE)")
		cls.ae2 = person("ae2", "TC Vertrieb (AE)")
		cls.buchhaltung = person("buha", "TC Buchhaltung")
		cls.gf = person("gf-ae", "TC Geschäftsführung", "TC Vertrieb (AE)")
		cls.eigener = kunde("Testträger eigener Kunde")
		cls.fremder = kunde("Testträger fremder Kunde")
		frappe.db.set_value("Customer", cls.eigener, "account_manager", cls.ae1)
		frappe.db.set_value("Customer", cls.fremder, "account_manager", cls.ae2)
		cls.r_eigen = rechnung(cls.eigener)
		cls.r_fremd = rechnung(cls.fremder)

	def tearDown(self):
		frappe.set_user("Administrator")

	def sichtbar(self, user):
		frappe.set_user(user)
		namen = set(frappe.get_list("Sales Invoice", filters={"name": ["in", [self.r_eigen, self.r_fremd]]}, pluck="name"))
		frappe.set_user("Administrator")
		return namen

	def test_vertrieb_sieht_nur_eigene_rechnungen(self):
		self.assertEqual(self.sichtbar(self.ae1), {self.r_eigen})
		self.assertEqual(self.sichtbar(self.ae2), {self.r_fremd})
		self.assertTrue(frappe.has_permission("Sales Invoice", "read", self.r_eigen, user=self.ae1))
		self.assertFalse(frappe.has_permission("Sales Invoice", "read", self.r_fremd, user=self.ae1))

	def test_breitere_rolle_sieht_alles(self):
		self.assertEqual(self.sichtbar(self.buchhaltung), {self.r_eigen, self.r_fremd})
		self.assertEqual(self.sichtbar(self.gf), {self.r_eigen, self.r_fremd})
		self.assertFalse(eigene_kunden.begrenzt(self.gf))
		self.assertTrue(eigene_kunden.begrenzt(self.ae1))

	def test_zahlung_nur_von_kunden(self):
		doc = frappe._dict(doctype="Payment Entry", party_type="Supplier", party=self.eigener)
		self.assertFalse(eigene_kunden.darf(doc, "read", self.ae1))
		doc.party_type = "Customer"
		self.assertTrue(eigene_kunden.darf(doc, "read", self.ae1))
		self.assertIn("party_type", eigene_kunden.bedingung("Payment Entry", self.ae1))
		self.assertEqual(eigene_kunden.bedingung("Payment Entry", self.buchhaltung), "")
