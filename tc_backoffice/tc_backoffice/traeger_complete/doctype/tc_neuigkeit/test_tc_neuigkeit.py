"""BO-20: „Was ist neu?“ und geplante Aktualisierung gegen den Simulator des Produkts."""

import json
import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from tc_backoffice import neuigkeiten, produkt
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, sim
from tc_backoffice.einrichtung.test_rechte import person


def im_sim() -> dict:
	return sim("/sim/zustand").json()


def auftraege(schluessel: str) -> list[str]:
	return frappe.get_all("TC Produktauftrag", filters={"kundennummer": schluessel, "status": "Offen"}, order_by="creation asc", pluck="name")


def alle_ausfuehren(schluessel: str):
	for name in auftraege(schluessel):
		ausfuehren(name)


def neuigkeit(titel="Neue Kursliste", text="Die Kursliste lässt sich jetzt filtern.", funktion=None, **werte):
	return frappe.get_doc({"doctype": "TC Neuigkeit", "titel": titel, "text": text, "funktion": funktion, **werte}).insert()


def aktualisierung(stunden=24, dauer=2, hinweis="Kurze Pause am Abend.", **werte):
	beginn = add_to_date(now_datetime(), hours=stunden)
	return frappe.get_doc(
		{"doctype": "TC Aktualisierung", "beginn": beginn, "ende": add_to_date(beginn, hours=dauer), "hinweis": hinweis, **werte}
	).insert()


class TestNeuigkeiten(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.technik = person("technik", "TC Technik und Betrieb")
		cls.support = person("support", "TC Onboarding und Support")
		cls.vertrieb = person("ae", "TC Vertrieb (AE)")

	def setUp(self):
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.produkt_aktiv = 1
		doc.produkt_url = SIM + "/api/betreiber/v1"
		doc.save()
		sim("/sim/zuruecksetzen")
		frappe.cache.delete_value("tc_produkt_funktionen")
		frappe.db.set_value("TC Aktualisierung", {"zustand": "Eingetragen"}, "zustand", "Abgesagt")

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	# --- „Was ist neu?“: anlegen, veröffentlichen, zurückziehen --------------------------

	def test_anlegen_veroeffentlichen_zurueckziehen(self):
		doc = neuigkeit(funktion="courses")
		self.assertEqual(doc.art, "Neu")
		alle_ausfuehren(doc.name)
		eintrag = im_sim()["neuigkeiten"][doc.name]
		self.assertEqual((eintrag["art"], eintrag["titel"], eintrag["funktion"], eintrag["zustand"]), ("neu", "Neue Kursliste", "courses", "entwurf"))
		self.assertEqual(frappe.db.get_value("TC Neuigkeit", doc.name, "stand_im_produkt"), "Entwurf")

		neuigkeiten.veroeffentlichen(doc.name)
		alle_ausfuehren(doc.name)
		self.assertEqual(im_sim()["neuigkeiten"][doc.name]["zustand"], "veroeffentlicht")
		doc.reload()
		self.assertEqual((doc.zustand, doc.stand_im_produkt), ("Veröffentlicht", "Veröffentlicht"))
		self.assertTrue(doc.veroeffentlicht_am)

		neuigkeiten.zurueckziehen(doc.name)
		alle_ausfuehren(doc.name)
		self.assertEqual(im_sim()["neuigkeiten"][doc.name]["zustand"], "zurueckgezogen")
		doc.reload()
		self.assertEqual((doc.zustand, doc.stand_im_produkt), ("Zurückgezogen", "Zurückgezogen"))

		# wieder veröffentlichen ist erlaubt
		neuigkeiten.veroeffentlichen(doc.name)
		alle_ausfuehren(doc.name)
		self.assertEqual(im_sim()["neuigkeiten"][doc.name]["zustand"], "veroeffentlicht")

	def test_aenderung_im_entwurf_geht_ans_produkt(self):
		doc = neuigkeit()
		doc.titel = "Geänderter Titel"
		doc.save()
		alle_ausfuehren(doc.name)
		self.assertEqual(im_sim()["neuigkeiten"][doc.name]["titel"], "Geänderter Titel")

	def test_art_wie_im_produkt(self):
		"""Das Produkt verlangt die Art (Neu, Verbessert, Behoben); sie geht mit jedem Speichern mit."""
		doc = neuigkeit(art="Behoben")
		alle_ausfuehren(doc.name)
		self.assertEqual(im_sim()["neuigkeiten"][doc.name]["art"], "behoben")
		doc.art = "Verbessert"
		doc.save()
		alle_ausfuehren(doc.name)
		self.assertEqual(im_sim()["neuigkeiten"][doc.name]["art"], "verbessert")
		self.assertRaises(frappe.ValidationError, neuigkeit, art="Geändert")
		neuigkeiten.veroeffentlichen(doc.name)
		doc.reload()
		doc.art = "Neu"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_unbekannte_funktion_lehnt_das_produkt_ab(self):
		doc = neuigkeit(funktion="gibt-es-nicht")
		[name] = auftraege(doc.name)
		auftrag = ausfuehren(name)
		self.assertEqual(auftrag.status, "Fehler")
		self.assertIn("funktion_unbekannt", auftrag.letzter_fehler)

	def test_titel_einzeilig(self):
		self.assertRaises(frappe.ValidationError, neuigkeit, titel="Zwei\nZeilen")

	def test_reihenfolge_veroeffentlichen_wartet_auf_anlegen(self):
		doc = neuigkeit()
		anlegen = auftraege(doc.name)[0]
		veroeffentlichen = neuigkeiten.veroeffentlichen(doc.name)
		# Das Veröffentlichen kommt zuerst dran, wartet aber auf das Anlegen.
		self.assertEqual(ausfuehren(veroeffentlichen).status, "Offen")
		self.assertNotIn(doc.name, im_sim()["neuigkeiten"])
		self.assertEqual(ausfuehren(anlegen).status, "Erledigt")
		self.assertEqual(ausfuehren(veroeffentlichen).status, "Erledigt")
		self.assertEqual(im_sim()["neuigkeiten"][doc.name]["zustand"], "veroeffentlicht")

	def test_hin_und_her_bleibt_in_der_reihenfolge(self):
		doc = neuigkeit()
		neuigkeiten.veroeffentlichen(doc.name)
		neuigkeiten.zurueckziehen(doc.name)
		neuigkeiten.veroeffentlichen(doc.name)
		self.assertEqual(len(auftraege(doc.name)), 4)
		alle_ausfuehren(doc.name)
		self.assertEqual(im_sim()["neuigkeiten"][doc.name]["zustand"], "veroeffentlicht")

	def test_stoerung_wird_wiederholt(self):
		doc = neuigkeit()
		sim("/sim/stoerung", {"anzahl": 1})
		name = auftraege(doc.name)[0]
		self.assertEqual(ausfuehren(name).status, "Offen")
		self.assertEqual(ausfuehren(name).status, "Erledigt")
		self.assertIn(doc.name, im_sim()["neuigkeiten"])

	def test_bearbeiten_nur_im_entwurf(self):
		doc = neuigkeit()
		neuigkeiten.veroeffentlichen(doc.name)
		doc.reload()
		doc.text = "Nachträglich geändert"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_zustand_nur_ueber_knoepfe(self):
		doc = neuigkeit()
		doc.zustand = "Veröffentlicht"
		self.assertRaises(frappe.ValidationError, doc.save)
		self.assertRaises(frappe.ValidationError, neuigkeiten.zurueckziehen, doc.name)

	def test_text_ohne_mailadressen_und_laenge(self):
		self.assertRaises(frappe.ValidationError, neuigkeit, text="Fragen an hilfe@beispiel.invalid")
		self.assertRaises(frappe.ValidationError, neuigkeit, titel="x" * 121)
		self.assertRaises(frappe.ValidationError, neuigkeit, text="x" * 4001)
		self.assertRaises(frappe.ValidationError, neuigkeit, text="mit \x07 Steuerzeichen")

	def test_loeschen_nur_als_entwurf_ohne_uebergabe(self):
		doc = neuigkeit()
		alle_ausfuehren(doc.name)
		self.assertRaises(frappe.ValidationError, frappe.delete_doc, "TC Neuigkeit", doc.name)

	def test_funktionen_aus_dem_produkt(self):
		schluessel = [f["schluessel"] for f in neuigkeiten.funktionen()]
		self.assertIn("courses", schluessel)
		self.assertEqual(len(schluessel), 33)  # der ganze Katalog des Produkts: 20 Grund- und 13 Zusatzfunktionen

	def test_ausgeschaltet_bleibt_offen(self):
		frappe.db.set_single_value("TC Einstellungen", "produkt_aktiv", 0)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		doc = neuigkeit()
		produkt.auftrag_ausfuehren(auftraege(doc.name)[0])
		self.assertEqual(len(auftraege(doc.name)), 1)
		self.assertEqual(neuigkeiten.funktionen(), [])

	# --- Geplante Aktualisierung: eintragen, absagen -------------------------------------

	def test_eintragen_und_absagen(self):
		doc = aktualisierung()
		neuigkeiten.eintragen(doc.name)
		alle_ausfuehren("wartung")
		wartung = im_sim()["wartung"]
		self.assertEqual(wartung["hinweis"], "Kurze Pause am Abend.")
		self.assertIn("+", wartung["beginn"][10:])  # mit Zeitzone
		doc.reload()
		self.assertEqual((doc.zustand, doc.stand_im_produkt), ("Eingetragen", "Eingetragen"))

		neuigkeiten.absagen(doc.name)
		alle_ausfuehren("wartung")
		self.assertIsNone(im_sim()["wartung"])
		doc.reload()
		self.assertEqual((doc.zustand, doc.stand_im_produkt), ("Abgesagt", "Abgesagt"))

	def test_neues_zeitfenster_ersetzt_altes(self):
		erstes = aktualisierung(stunden=24)
		neuigkeiten.eintragen(erstes.name)
		zweites = aktualisierung(stunden=48, hinweis="Verschoben.")
		neuigkeiten.eintragen(zweites.name)
		alle_ausfuehren("wartung")
		self.assertEqual(im_sim()["wartung"]["hinweis"], "Verschoben.")
		self.assertEqual(frappe.db.get_value("TC Aktualisierung", erstes.name, "zustand"), "Ersetzt")
		self.assertRaises(frappe.ValidationError, neuigkeiten.absagen, erstes.name)

	def test_absagen_wartet_auf_eintragen(self):
		doc = aktualisierung()
		eintragen = neuigkeiten.eintragen(doc.name)
		absagen = neuigkeiten.absagen(doc.name)
		self.assertEqual(ausfuehren(absagen).status, "Offen")
		ausfuehren(eintragen)
		ausfuehren(absagen)
		self.assertIsNone(im_sim()["wartung"])

	def test_zeitfenster_pruefen(self):
		self.assertRaises(frappe.ValidationError, aktualisierung, dauer=-1)
		vorbei = aktualisierung(stunden=-5, dauer=1)
		self.assertRaises(frappe.ValidationError, neuigkeiten.eintragen, vorbei.name)
		self.assertRaises(frappe.ValidationError, aktualisierung, hinweis="Fragen an technik@beispiel.invalid")
		# Grenzen wie im Produkt: höchstens 24 Stunden, Hinweis bis 200 Zeichen, keine Telefonnummer
		self.assertRaises(frappe.ValidationError, aktualisierung, dauer=25)
		self.assertRaises(frappe.ValidationError, aktualisierung, hinweis="x" * 201)
		self.assertRaises(frappe.ValidationError, aktualisierung, hinweis="Fragen unter 030 1234567")
		aktualisierung(dauer=24, hinweis="x" * 200)

	def test_vorlauf_der_ankuendigung(self):
		"""Plattform-Einstellung „Vorlauf der Ankündigung (Stunden)“: Vorschlag 24, erlaubt 1 bis 168, geht mit dem Zeitfenster ans Produkt."""
		doc = aktualisierung()
		self.assertEqual(doc.vorlauf_stunden, 24)
		self.assertRaises(frappe.ValidationError, aktualisierung, vorlauf_stunden=169)
		self.assertRaises(frappe.ValidationError, aktualisierung, vorlauf_stunden=-1)
		doc = aktualisierung(vorlauf_stunden=72)
		neuigkeiten.eintragen(doc.name)
		alle_ausfuehren("wartung")
		self.assertEqual(im_sim()["wartung"]["vorlauf_stunden"], 72)
		doc.reload()
		doc.vorlauf_stunden = 12
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_eingetragen_nicht_mehr_aendern(self):
		doc = aktualisierung()
		neuigkeiten.eintragen(doc.name)
		doc.reload()
		doc.hinweis = "Anders"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_nutzlast_ohne_personendaten(self):
		doc = aktualisierung()
		name = neuigkeiten.eintragen(doc.name)
		self.assertEqual(set(json.loads(frappe.db.get_value("TC Produktauftrag", name, "nutzlast"))["daten"]), {"beginn", "ende", "hinweis", "vorlauf_stunden"})

	# --- Rechte --------------------------------------------------------------------------

	def test_rechte(self):
		for doctype in ("TC Neuigkeit", "TC Aktualisierung"):
			self.assertTrue(frappe.has_permission(doctype, "create", user=self.technik))
			self.assertTrue(frappe.has_permission(doctype, "read", user=self.support))
			self.assertFalse(frappe.has_permission(doctype, "write", user=self.support))
			self.assertFalse(frappe.has_permission(doctype, "read", user=self.vertrieb))
			self.assertFalse(frappe.has_permission(doctype, "delete", user=self.support))

	def test_support_darf_nicht_veroeffentlichen(self):
		doc = neuigkeit()
		akt = aktualisierung()
		frappe.set_user(self.support)
		self.assertRaises(frappe.PermissionError, neuigkeiten.veroeffentlichen, doc.name)
		self.assertRaises(frappe.PermissionError, neuigkeiten.eintragen, akt.name)
		self.assertRaises(frappe.PermissionError, neuigkeiten.funktionen)

	def test_technik_pflegt(self):
		frappe.set_user(self.technik)
		doc = neuigkeit()
		neuigkeiten.veroeffentlichen(doc.name)
		akt = aktualisierung()
		neuigkeiten.eintragen(akt.name)
		frappe.set_user("Administrator")
		alle_ausfuehren(doc.name)
		alle_ausfuehren("wartung")
		self.assertEqual(im_sim()["neuigkeiten"][doc.name]["zustand"], "veroeffentlicht")
		self.assertIsNotNone(im_sim()["wartung"])
