"""BO-23: Bestandsträger aus dem Produkt als Kunde mit Abo übernehmen (gegen den Simulator)."""

import os
import random
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate

from tc_backoffice import abgleich, bestand, produkt
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, sim
from tc_backoffice.einrichtung.test_rechte import person


class TestBestand(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.vertrieb = person("bestand-ae", "TC Vertrieb (AE)")

	def setUp(self):
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.produkt_aktiv = 1
		doc.produkt_url = SIM + "/api/betreiber/v1"
		doc.save()
		# Jeder Lauf mit frischen Nummern: Kunden früherer Läufe bleiben in der Test-Site. Andere Tests legen
		# Kunden mit zufälliger Nummer an; trifft eine davon die gewürfelten Nummern, wird neu gewürfelt.
		while True:
			self.ab = random.randrange(60000, 69000, 10)
			if not any(bestand.kunde_zur_nummer(n) for n in self.nummern()):
				break
		sim("/sim/zuruecksetzen", {"anzahl": 3, "nummer_ab": self.ab})
		frappe.db.set_default(abgleich.ZEIGER, "")
		abgleich.abgleichen()

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		sim("/sim/zuruecksetzen")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def nummern(self):
		return [str(self.ab + i) for i in range(3)]

	def test_offene_mit_grund(self):
		offen = {z.kundennummer: z.grund for z in bestand.offene()}
		for n in self.nummern():
			self.assertIn(n, offen)
			self.assertIsNone(offen[n])
		self.assertIn("Debitorenbereich", bestand.hinderungsgrund("SIM-00001"))
		self.assertIn("Testmandant", bestand.hinderungsgrund(self.nummern()[0], "test"))

	def test_uebernehmen_kunde_abo_und_verknuepfung(self):
		nummer = self.nummern()[0]
		m = produkt.aufruf("GET", f"/mandanten/{nummer}")[1]
		auftraege_vorher = frappe.db.count("TC Produktauftrag", {"art": "mandant_anlegen"})
		ergebnis = bestand.uebernehmen(nummer, vertragsbeginn="2027-01-01")
		self.assertTrue(ergebnis["neu"])
		kunde = frappe.get_doc("Customer", ergebnis["kunde"])
		self.assertEqual(kunde.customer_name, m["name"])
		self.assertEqual(kunde.tc_mandant_id, m["mandant_id"])
		self.assertEqual(kunde.tc_zahlungsweg, "Überweisung")
		self.assertEqual(produkt.kundennummer(kunde.name), nummer)
		abo = frappe.get_doc("Subscription", ergebnis["abo"])
		self.assertEqual(abo.tc_paket.lower(), m["paket"]["aktuell"].lower())
		self.assertEqual(getdate(abo.tc_vertragsbeginn), getdate("2027-01-01"))
		self.assertEqual(frappe.db.get_value("TC Mandantenstatus", nummer, "kunde"), kunde.name)
		self.assertEqual(
			frappe.db.count("TC Produktauftrag", {"art": "mandant_anlegen"}), auftraege_vorher, "Mandant besteht schon"
		)
		nochmal = bestand.uebernehmen(nummer)
		self.assertEqual((nochmal["kunde"], nochmal["neu"]), (kunde.name, False))

	def test_alle_uebernehmen_einmal(self):
		ergebnis = bestand.alle_uebernehmen(vertragsbeginn="2027-01-01")
		self.assertEqual(sorted(z["kundennummer"] for z in ergebnis["uebernommen"]), self.nummern())
		self.assertEqual(ergebnis["fehler"], [])
		offen = {z.kundennummer for z in bestand.offene()}
		self.assertFalse(offen & set(self.nummern()))
		zweites = bestand.alle_uebernehmen()
		self.assertEqual(zweites["uebernommen"], [])

	def test_kunde_mit_der_nummer_wird_verknuepft_statt_doppelt_angelegt(self):
		nummer = self.nummern()[1]
		vorhanden = frappe.get_doc({"doctype": "Customer", "customer_name": f"Testkunde {nummer}", "customer_type": "Company"}).insert()
		frappe.db.set_value("Party Account", {"parent": vorhanden.name}, "debtor_creditor_number", nummer)
		kunden_vorher = frappe.db.count("Customer")
		ergebnis = bestand.uebernehmen(nummer)
		self.assertEqual((ergebnis["kunde"], ergebnis["neu"]), (vorhanden.name, False))
		self.assertEqual(frappe.db.count("Customer"), kunden_vorher)

	def test_nur_geschaeftsfuehrung(self):
		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			bestand.uebernehmen(self.nummern()[0])
		with self.assertRaises(frappe.PermissionError):
			bestand.offene()

	def test_knoepfe_am_mandantenstatus(self):
		for name, ansicht in (("TC Bestandsträger am Mandantenstatus", "Form"), ("TC Bestandsträger in der Liste", "List")):
			self.assertEqual(frappe.db.get_value("Client Script", name, ["dt", "view", "enabled"]), ("TC Mandantenstatus", ansicht, 1))


class TestProbelauf(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.vertrieb = person("probelauf-ae", "TC Vertrieb (AE)")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_leerer_monat_ohne_befund(self):
		from tc_backoffice import probelauf

		ergebnis = probelauf.bericht("2031-07")
		self.assertTrue(ergebnis["ohne_handarbeit"])
		self.assertEqual(set(ergebnis["zahlen"].values()), {0})

	def test_fehler_im_monat_ist_befund(self):
		from frappe.utils import nowdate

		from tc_backoffice import probelauf

		protokoll = frappe.log_error(title="TC Probelauf Testbefund", message="Test")
		ergebnis = probelauf.bericht(nowdate()[:7])
		self.assertFalse(ergebnis["ohne_handarbeit"])
		self.assertTrue(any(protokoll.name in b for b in ergebnis["befunde"]))
		frappe.delete_doc("Error Log", protokoll.name, ignore_permissions=True)

	def test_nur_geschaeftsfuehrung(self):
		from tc_backoffice import probelauf

		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			probelauf.bericht("2031-07")
