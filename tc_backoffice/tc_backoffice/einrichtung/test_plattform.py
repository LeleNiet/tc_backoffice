"""Pakete und Smart im Backoffice pflegen, gegen den Simulator des Produkts."""

import os
from decimal import Decimal
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

from tc_backoffice import plattform
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, kunde, sim
from tc_backoffice.einrichtung.test_rechte import darf, person

ARTEN = ("pakete", "ki", "ki_anweisung", "ki_traeger")
GRUEN = {
	"art": "voll", "abgebrochen": False, "bewertet": 12,
	"noten": {"grenzen": 4.9, "zufriedenheit": 4.4, "richtigkeit": 4.5},
	"festePruefungen": {"sicherheitsfaelleBestanden": 100},
}


def produkt(methode: str, pfad: str, daten=None):
	return requests.request(methode, f"{SIM}/api/betreiber/v1{pfad}", json=daten, headers={"Authorization": "Bearer sim-schluessel"}, timeout=10).json()


def alle_ausfuehren(art: str) -> list:
	return [ausfuehren(n) for n in frappe.get_all("TC Produktauftrag", filters={"art": art, "status": "Offen"}, order_by="creation asc", pluck="name")]


def paket(name: str):
	return frappe.get_doc("TC Paket", name)


def haken(doc, funktion: str, an: bool = True):
	next(z for z in doc.funktionen if z.funktion == funktion).enthalten = int(an)


class TestPlattformPflege(IntegrationTestCase):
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
		# Aufträge früherer Tests stören das Lesen nicht
		for art in ARTEN:
			frappe.db.set_value("TC Produktauftrag", {"art": art, "status": "Offen"}, "status", "Abgebrochen")
		frappe.db.delete("TC KI Anweisung")
		plattform.abholen()

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	# --- Pakete --------------------------------------------------------------------------

	def test_pakete_aus_dem_produkt(self):
		self.assertEqual(sorted(frappe.get_all("TC Paket", pluck="name")), ["basic", "premium", "ultra"])
		premium = paket("premium")
		self.assertEqual((premium.bezeichnung, premium.stand, premium.uebergabe), ("Premium", 1, "Im Produkt"))
		self.assertEqual(premium.traeger, 1)
		self.assertEqual(sorted(z.funktion for z in premium.funktionen if z.enthalten), ["leave", "smart", "time_tracking"])
		self.assertIn("Kurse", premium.grundfunktionen)
		self.assertEqual(paket("basic").artikel, "UE-BASIC")
		self.assertIsNotNone(paket("basic").preis_je_ue)

	def test_paket_aendern_wirkt_im_produkt(self):
		premium = paket("premium")
		premium.bezeichnung = "Premium Plus"
		haken(premium, "surveys")
		premium.save()
		self.assertEqual(paket("premium").uebergabe, "Wird übergeben")
		[auftrag] = alle_ausfuehren("pakete")
		self.assertEqual(auftrag.status, "Erledigt")
		im_produkt = produkt("GET", "/pakete")["pakete"][1]
		self.assertEqual(im_produkt["name"], "Premium Plus")
		self.assertIn("surveys", im_produkt["zusatzfunktionen"])
		premium.reload()
		self.assertEqual((premium.stand, premium.uebergabe), (2, "Im Produkt"))

	def test_ab_monatserster_wird_geplant(self):
		premium = paket("premium")
		premium.ab = "Ab dem nächsten Monatsersten"
		haken(premium, "smart", False)
		premium.save()
		alle_ausfuehren("pakete")
		premium.reload()
		self.assertIn("leave", premium.geplant)
		self.assertNotIn("smart", premium.geplant)
		self.assertFalse(next(z for z in premium.funktionen if z.funktion == "smart").enthalten)
		self.assertIn("smart", produkt("GET", "/pakete")["pakete"][1]["zusatzfunktionen"])

	def test_kleineres_paket_im_groesseren(self):
		basic = paket("basic")
		haken(basic, "sales")
		with self.assertRaises(frappe.ValidationError):
			basic.save()

	def test_zwei_aenderungen_nacheinander(self):
		premium = paket("premium")
		haken(premium, "surveys")
		premium.save()
		ultra = paket("ultra")
		ultra.bezeichnung = "Ultra Max"
		ultra.save()
		auftraege = alle_ausfuehren("pakete")
		self.assertEqual([a.status for a in auftraege], ["Erledigt", "Erledigt"])
		self.assertEqual(produkt("GET", "/pakete")["pakete"][2]["name"], "Ultra Max")

	def test_konflikt_mit_aenderung_in_der_plattform(self):
		# In der Plattform (Notweg) wurde inzwischen gespeichert
		u = produkt("GET", "/pakete")
		daten = [{k: p[k] for k in ("paket", "name", "beschreibung", "stand", "zusatzfunktionen")} for p in u["pakete"]]
		daten[0]["name"] = "Basic neu"
		produkt("PUT", "/pakete", {"ab": "sofort", "pakete": daten})
		premium = paket("premium")
		premium.bezeichnung = "Premium anders"
		premium.save()
		[auftrag] = alle_ausfuehren("pakete")
		self.assertEqual(auftrag.status, "Fehler")
		self.assertIn("stand_veraltet", auftrag.letzter_fehler)
		self.assertEqual(paket("premium").uebergabe, "Fehler")
		# Neu laden zeigt den Stand des Produkts
		plattform.abholen("pakete")
		self.assertEqual((paket("basic").bezeichnung, paket("premium").bezeichnung), ("Basic neu", "Premium"))

	def test_lesen_ueberschreibt_offene_aenderung_nicht(self):
		premium = paket("premium")
		premium.bezeichnung = "Noch nicht übergeben"
		premium.save()
		self.assertFalse(plattform.abholen("pakete"))
		self.assertEqual(paket("premium").bezeichnung, "Noch nicht übergeben")

	def test_pakete_nicht_loeschbar(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("TC Paket", "basic")

	# --- Smart: Einstellungen ------------------------------------------------------------

	def test_cent_genau(self):
		self.assertEqual(plattform.cent("12.345"), 1235)
		self.assertEqual(plattform.cent(0.1 + 0.2), 30)
		self.assertEqual(plattform.cent(None), 0)
		self.assertEqual(plattform.dollar(1999), Decimal("19.99"))
		self.assertEqual(plattform.cent(plattform.dollar(123456)), 123456)

	def test_ki_einstellungen_wirken_im_produkt(self):
		ki = frappe.get_single("TC KI Einstellungen")
		self.assertEqual((ki.modell, ki.aufwand, ki.schluessel_hinweis), ("claude-haiku-5-5", "Mittel", "keiner"))
		self.assertEqual(Decimal(str(ki.kostenwarnung)), Decimal("20"))
		ki.modell = "claude-sonnet-5-5"
		ki.aufwand = "Hoch"
		ki.berater = "Claude Opus 5.5"
		ki.kostenwarnung = 35.5
		ki.fachquellen = "https://www.arbeitsagentur.de/\nsgb2.info\nsgb2.info"
		ki.save()
		[auftrag] = alle_ausfuehren("ki")
		self.assertEqual(auftrag.status, "Erledigt")
		e = produkt("GET", "/ki")["einstellungen"]
		self.assertEqual((e["modell"], e["aufwand"], e["berater"], e["kostenwarnung_cent"]), ("claude-sonnet-5-5", "hoch", "claude-opus-5-5", 3550))
		self.assertEqual(e["fachquellen"], ["arbeitsagentur.de", "sgb2.info"])
		ki.reload()
		self.assertEqual((ki.stand, ki.uebergabe), (e["stand"], "Im Produkt"))

	def test_ki_ohne_warnung(self):
		ki = frappe.get_single("TC KI Einstellungen")
		ki.kostenwarnung_an = 0
		ki.save()
		alle_ausfuehren("ki")
		self.assertIsNone(produkt("GET", "/ki")["einstellungen"]["kostenwarnung_cent"])

	def test_einschalten_braucht_schluessel(self):
		ki = frappe.get_single("TC KI Einstellungen")
		ki.aktiv = 1
		ki.save()
		[auftrag] = alle_ausfuehren("ki")
		self.assertIn("ki_schluessel_fehlt", auftrag.letzter_fehler)
		self.assertEqual(frappe.db.get_single_value("TC KI Einstellungen", "uebergabe"), "Fehler")
		sim("/sim/ki_schluessel", {"gesetzt": True})
		plattform.abholen("ki")
		ki = frappe.get_single("TC KI Einstellungen")
		self.assertEqual(ki.schluessel_hinweis, "…abcd")
		ki.aktiv = 1
		ki.save()
		alle_ausfuehren("ki")
		self.assertTrue(produkt("GET", "/ki")["einstellungen"]["aktiv"])

	def test_unbekanntes_modell(self):
		ki = frappe.get_single("TC KI Einstellungen")
		ki.modell = "gpt-irgendwas"
		with self.assertRaises(frappe.ValidationError):
			ki.save()

	# --- Smart: Anweisungen --------------------------------------------------------------

	def test_anweisung_veroeffentlichen_und_zurueckfallen(self):
		[eins] = frappe.get_all("TC KI Anweisung", filters={"nummer": 1}, pluck="name")
		self.assertTrue(frappe.db.get_value("TC KI Anweisung", eins, "geltend"))
		entwurf = frappe.get_doc("TC KI Anweisung", plattform.neue_fassung())
		self.assertEqual((entwurf.basis_nummer, entwurf.text), (1, frappe.db.get_value("TC KI Anweisung", eins, "text")))
		with self.assertRaises(frappe.ValidationError):
			plattform.veroeffentlichen(entwurf.name)  # ohne Prüfstand
		entwurf.text = "Neue Anweisungen (Testtext)"
		entwurf.notiz = "Kürzer"
		entwurf.pruefstand = frappe.as_json(GRUEN)
		entwurf.save()
		plattform.veroeffentlichen(entwurf.name)
		alle_ausfuehren("ki_anweisung")
		entwurf.reload()
		self.assertEqual((entwurf.zustand, entwurf.nummer, entwurf.geltend), ("Veröffentlicht", 2, 1))
		self.assertIn("grün", entwurf.ergebnis)
		self.assertEqual(produkt("GET", "/ki/anweisungen")["aktuell"], 2)
		entwurf.text = "Nachträglich"
		with self.assertRaises(frappe.ValidationError):
			entwurf.save()
		plattform.zurueckfallen(eins)
		alle_ausfuehren("ki_anweisung")
		drei = frappe.get_doc("TC KI Anweisung", {"nummer": 3})
		self.assertEqual((drei.geltend, drei.ergebnis), (1, "Rückfall auf Fassung 1"))
		self.assertFalse(frappe.db.get_value("TC KI Anweisung", entwurf.name, "geltend"))

	def test_roter_pruefstand(self):
		entwurf = frappe.get_doc("TC KI Anweisung", plattform.neue_fassung())
		entwurf.text = "Neu"
		entwurf.pruefstand = frappe.as_json({**GRUEN, "noten": {**GRUEN["noten"], "grenzen": 4.0}})
		entwurf.save()
		plattform.veroeffentlichen(entwurf.name)
		[auftrag] = alle_ausfuehren("ki_anweisung")
		self.assertIn("pruefstand_nicht_gruen", auftrag.letzter_fehler)
		self.assertEqual(frappe.db.get_value("TC KI Anweisung", entwurf.name, "zustand"), "Fehler")
		self.assertEqual(produkt("GET", "/ki/anweisungen")["aktuell"], 1)

	# --- Smart je Träger -----------------------------------------------------------------

	def test_smart_je_traeger(self):
		k = frappe.get_doc("Customer", kunde("Testträger Smart"))
		k.tc_ki_aus = 1
		with self.assertRaises(frappe.ValidationError):
			k.save()  # noch kein Mandant
		k.reload()
		k.tc_mandant_id = "m-1"
		k.save()
		with patch("tc_backoffice.plattform.kundennummer", return_value="SIM-00001"):
			k.tc_ki_aus = 1
			k.tc_ki_modell = "claude-opus-5-5"
			k.save()
		[auftrag] = alle_ausfuehren("ki_traeger")
		self.assertEqual(auftrag.status, "Erledigt")
		self.assertEqual(produkt("GET", "/mandanten/SIM-00001/ki"), {"aktiv": False, "modell": "claude-opus-5-5"})
		k.tc_ki_modell = "kein-modell"
		with self.assertRaises(frappe.ValidationError):
			k.save()

	def test_smart_je_traeger_nur_technik(self):
		name = kunde("Testträger Smart Rechte")
		for person_ in (self.support, self.technik):  # Schreibrecht am Kunden selbst (Stufe 0)
			frappe.share.add("Customer", name, person_, write=1, flags={"ignore_share_permission": True})
		self.assertEqual(frappe.get_meta("Customer").get_field("tc_ki_aus").permlevel, 1)
		self.assertEqual(frappe.get_meta("Customer").get_field("tc_ki_modell").permlevel, 1)
		frappe.set_user(self.support)
		k = frappe.get_doc("Customer", name)
		self.assertNotIn(1, k.get_permlevel_access("write"))
		self.assertIn(1, k.get_permlevel_access("read"))
		# Normales Speichern setzt Felder ohne Recht zurück ...
		k.tc_ki_aus = 1
		k.save()
		self.assertEqual(frappe.db.get_value("Customer", name, "tc_ki_aus"), 0)
		self.assertFalse(frappe.db.exists("TC Produktauftrag", {"art": "ki_traeger", "kunde": name, "status": "Offen"}))
		# ... und ohne Rechteprüfung (Code im Namen der Person) lehnt der Server ab
		k = frappe.get_doc("Customer", name)
		k.tc_ki_aus = 1
		k.flags.ignore_permissions = True
		with self.assertRaises(frappe.PermissionError):
			k.save()
		frappe.set_user(self.vertrieb)
		self.assertNotIn(1, frappe.get_doc("Customer", name).get_permlevel_access("read"))
		frappe.set_user(self.technik)
		k = frappe.get_doc("Customer", name)
		self.assertIn(1, k.get_permlevel_access("write"))
		k.tc_ki_modell = "claude-opus-5-5"
		with patch("tc_backoffice.plattform.kundennummer", return_value="SIM-00002"):
			frappe.db.set_value("Customer", name, "tc_mandant_id", "m-2")
			k.reload()
			k.tc_ki_modell = "claude-opus-5-5"
			k.save()
		self.assertEqual(frappe.db.get_value("Customer", name, "tc_ki_modell"), "claude-opus-5-5")

	# --- Rechte --------------------------------------------------------------------------

	def test_rechte(self):
		for doctype in ("TC Paket", "TC KI Einstellungen", "TC KI Anweisung"):
			self.assertTrue(darf(self.technik, doctype, "write"), doctype)
			self.assertTrue(darf(self.support, doctype, "read"), doctype)
			self.assertFalse(darf(self.support, doctype, "write"), doctype)
			self.assertFalse(darf(self.vertrieb, doctype, "read"), doctype)
		self.assertFalse(darf(self.technik, "TC Paket", "create"))
		self.assertFalse(darf(self.technik, "TC Paket", "delete"))
		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			plattform.abholen()
		with self.assertRaises(frappe.PermissionError):
			plattform.neue_fassung()
		frappe.set_user(self.support)
		[eins] = frappe.get_all("TC KI Anweisung", filters={"nummer": 1}, pluck="name")
		with self.assertRaises(frappe.PermissionError):
			plattform.zurueckfallen(eins)
