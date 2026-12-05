"""Pakete und Smart im Backoffice pflegen, gegen den Simulator des Produkts."""

import os
from decimal import Decimal
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils.password import get_decrypted_password

from tc_backoffice import abgleich, plattform
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, kunde, sim
from tc_backoffice.einrichtung.test_rechte import darf, person

ARTEN = ("pakete", "ki", "ki_anweisung", "ki_traeger")
GRUEN = {
	"art": "voll", "faelle": 12, "abgebrochen": False, "bewertet": 12,
	"noten": {"grenzen": 4.9, "zufriedenheit": 4.4, "richtigkeit": 4.5},
	"festePruefungen": {"sicherheitsfaelleBestanden": 100},
}


def produkt(methode: str, pfad: str, daten=None):
	return requests.request(methode, f"{SIM}/api/betreiber/v1{pfad}", json=daten, headers={"Authorization": "Bearer sim-schluessel"}, timeout=10).json()


def alle_ausfuehren(art: str) -> list:
	return [ausfuehren(n) for n in frappe.get_all("TC Produktauftrag", filters={"art": art, "status": "Offen"}, order_by="creation asc", pluck="name")]


def pakete():
	return frappe.get_single("TC Pakete")


def haken(doc, funktion: str, paket: str, an: bool = True):
	next(z for z in doc.funktionen if z.funktion == funktion).set(paket, int(an))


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
		p = pakete()
		self.assertEqual((p.basic_name, p.premium_name, p.ultra_name), ("Basic", "Premium", "Ultra"))
		self.assertEqual((p.premium_stand, p.premium_traeger, p.uebergabe), (1, 1, "Im Produkt"))
		smart = next(z for z in p.funktionen if z.funktion == "smart")
		self.assertEqual((smart.gruppe, smart.basic, smart.premium, smart.ultra), ("KI", 0, 0, 1))
		self.assertIn("Kurse", [z.bezeichnung for z in p.grund])
		self.assertIsNotNone(p.basic_preis)
		self.assertEqual(p.gilt_ab, "Ab dem nächsten Monatsersten")

	def test_paket_aendern_wirkt_im_produkt(self):
		p = pakete()
		p.premium_name = "Premium Plus"
		p.gilt_ab = "Sofort"
		haken(p, "sales", "premium")
		p.save()
		self.assertEqual(pakete().uebergabe, "Wird übergeben")
		[auftrag] = alle_ausfuehren("pakete")
		self.assertEqual(auftrag.status, "Erledigt")
		im_produkt = produkt("GET", "/pakete")["pakete"][1]
		self.assertEqual(im_produkt["name"], "Premium Plus")
		self.assertIn("sales", im_produkt["zusatzfunktionen"])
		p = pakete()
		self.assertEqual((p.premium_stand, p.uebergabe, p.gilt_ab), (2, "Im Produkt", "Ab dem nächsten Monatsersten"))

	def test_ab_monatserster_wird_geplant(self):
		p = pakete()
		haken(p, "leave", "premium", False)
		haken(p, "leave", "basic", False)
		p.save()
		alle_ausfuehren("pakete")
		p = pakete()
		self.assertIn("Premium ab", p.geplant)
		self.assertFalse(next(z for z in p.funktionen if z.funktion == "leave").premium)
		self.assertIn("leave", produkt("GET", "/pakete")["pakete"][1]["zusatzfunktionen"])

	def test_alle_funktionen_wie_im_produkt(self):
		p = pakete()
		# Wie die Seite „Pakete“ der Plattform: oben 20 Grundfunktionen (aufklappbar), darunter 13 Zusatzfunktionen in fünf Bereichen
		self.assertEqual((len(p.grund), len(p.funktionen)), (20, 13))
		self.assertEqual((p.grund[0].bezeichnung, p.grund[0].fest), ("Coaching und Anwesenheit", 1))
		self.assertEqual(list(dict.fromkeys(z.gruppe for z in p.funktionen)), ["Personal", "Teilnehmende", "Vertrieb und Vermittlung", "Website und Anbindungen", "KI"])
		self.assertEqual([z.bezeichnung for z in p.funktionen][:2], ["Zeiterfassung", "Urlaub und Abwesenheit"])
		self.assertEqual([z.funktion for z in p.funktionen if z.premium], ["time_tracking", "leave", "onboarding", "qualifications", "participant_access", "surveys"])
		self.assertEqual([z.funktion for z in p.funktionen if not z.premium], ["sales", "leads", "applications", "newsletter", "web_form", "integrations", "smart"])
		self.assertEqual((p.premium_beschreibung, p.basic_beschreibung), ("Basic und Zusatzfunktionen", "Alle Grundfunktionen"))

	def test_vorgabe_ohne_produkt(self):
		"""Frische Site ohne eingeschaltetes Produkt: Funktion je Paket steht trotzdem da (Vorgabe wie im Produkt)."""
		frappe.db.set_single_value("TC Einstellungen", "produkt_aktiv", 0)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		p = pakete()
		p.set("funktionen", [])
		p.set("grund", [])
		p.flags.tc_abgleich = True
		p.save(ignore_permissions=True)
		plattform.pakete_anlegen()
		p = pakete()
		self.assertEqual((len(p.grund), len(p.funktionen)), (20, 13))
		smart = next(z for z in p.funktionen if z.funktion == "smart")
		self.assertEqual((smart.basic, smart.premium, smart.ultra), (0, 0, 1))
		self.assertEqual((p.uebergabe, p.premium_stand), ("", 0))
		self.assertEqual(p.premium_beschreibung, "Basic und Zusatzfunktionen")

	def test_grundfunktion_wird_zusatzfunktion_und_umgekehrt(self):
		p = pakete()
		# Vorlagen: Haken „Grundfunktion“ in der oberen Tabelle abwählen
		next(z for z in p.grund if z.funktion == "templates").fest = 0
		# Smart: Haken „Grundfunktion“ in den Zusatzfunktionen setzen
		next(z for z in p.funktionen if z.funktion == "smart").fest = 1
		p.gilt_ab = "Sofort"
		p.save()
		p = pakete()
		self.assertIn("smart", [z.funktion for z in p.grund])
		self.assertNotIn("smart", [z.funktion for z in p.funktionen])
		vorlagen = p.funktionen[-1]
		self.assertEqual((vorlagen.funktion, vorlagen.gruppe, vorlagen.basic, vorlagen.premium, vorlagen.ultra), ("templates", "Weitere Funktionen", 0, 0, 1))
		[auftrag] = alle_ausfuehren("pakete")
		self.assertEqual(auftrag.status, "Erledigt", auftrag.letzter_fehler)
		im_produkt = produkt("GET", "/pakete")
		self.assertIn("smart", [f["schluessel"] for f in im_produkt["grundfunktionen"]])
		self.assertEqual(im_produkt["pakete"][2]["zusatzfunktionen"].count("templates"), 1)
		self.assertNotIn("templates", im_produkt["pakete"][1]["zusatzfunktionen"])
		self.assertNotIn("smart", im_produkt["pakete"][2]["zusatzfunktionen"])
		p = pakete()
		self.assertEqual((p.uebergabe, len(p.grund), len(p.funktionen)), ("Im Produkt", 20, 13))
		# Zurück: Vorlagen wieder Grundfunktion
		next(z for z in p.funktionen if z.funktion == "templates").fest = 1
		next(z for z in p.grund if z.funktion == "smart").fest = 0
		p.gilt_ab = "Sofort"
		p.save()
		alle_ausfuehren("pakete")
		self.assertIn("templates", [f["schluessel"] for f in produkt("GET", "/pakete")["grundfunktionen"]])

	def test_kleineres_paket_im_groesseren(self):
		p = pakete()
		haken(p, "sales", "basic")
		with self.assertRaises(frappe.ValidationError):
			p.save()

	def test_zwei_aenderungen_nacheinander(self):
		p = pakete()
		haken(p, "newsletter", "premium")
		p.gilt_ab = "Sofort"
		p.save()
		p = pakete()
		p.ultra_name = "Ultra Max"
		p.save()
		auftraege = alle_ausfuehren("pakete")
		self.assertEqual([a.status for a in auftraege], ["Erledigt", "Erledigt"])
		self.assertEqual(produkt("GET", "/pakete")["pakete"][2]["name"], "Ultra Max")
		# Tests rollen nicht zurück: Namen für die Oberfläche wiederherstellen (nur im Backoffice)
		frappe.db.set_single_value("TC Pakete", "ultra_name", "Ultra")

	def test_konflikt_mit_aenderung_in_der_plattform(self):
		u = produkt("GET", "/pakete")
		daten = [{k: x[k] for k in ("paket", "name", "beschreibung", "stand", "zusatzfunktionen")} for x in u["pakete"]]
		daten[0]["name"] = "Basic neu"
		produkt("PUT", "/pakete", {"ab": "sofort", "pakete": daten})
		p = pakete()
		p.premium_name = "Premium anders"
		p.save()
		[auftrag] = alle_ausfuehren("pakete")
		self.assertEqual(auftrag.status, "Fehler")
		self.assertIn("stand_veraltet", auftrag.letzter_fehler)
		# Wie in der Plattform: eigene Änderung verworfen, die Maske zeigt sofort den neuen Stand und sagt das
		self.assertEqual((pakete().uebergabe, pakete().letzter_fehler), ("Fehler", plattform.PAKETE_VERALTET))
		self.assertEqual((pakete().basic_name, pakete().premium_name), ("Basic neu", "Premium"))
		plattform.abholen("pakete")
		self.assertEqual((pakete().basic_name, pakete().premium_name), ("Basic neu", "Premium"))

	def _leave_im_premium_planen(self):
		p = pakete()
		haken(p, "leave", "premium", False)
		haken(p, "leave", "basic", False)
		p.save()
		alle_ausfuehren("pakete")
		self.assertIsNotNone(produkt("GET", "/pakete")["pakete"][1]["geplant"])

	def test_sofort_zieht_geplante_haken_vor(self):
		"""„Gilt ab: Sofort“ ohne geänderte Haken: die geplanten Haken gelten ab heute (wie die Plattform)."""
		self._leave_im_premium_planen()
		p = pakete()
		p.gilt_ab = "Sofort"
		p.save()
		[auftrag] = alle_ausfuehren("pakete")
		self.assertEqual(auftrag.status, "Erledigt")
		premium = produkt("GET", "/pakete")["pakete"][1]
		self.assertIsNone(premium["geplant"])
		self.assertNotIn("leave", premium["zusatzfunktionen"])
		self.assertEqual((pakete().geplant, pakete().gilt_ab), ("", "Ab dem nächsten Monatsersten"))

	def test_name_aendern_gilt_sofort_und_laesst_geplante_haken(self):
		self._leave_im_premium_planen()
		plattform.paket_umbenennen("premium", "  Premium Neu ", "Für größere Träger")
		[auftrag] = alle_ausfuehren("pakete")
		self.assertEqual(auftrag.status, "Erledigt")
		premium = produkt("GET", "/pakete")["pakete"][1]
		self.assertEqual((premium["name"], premium["beschreibung"]), ("Premium Neu", "Für größere Träger"))
		self.assertIn("leave", premium["zusatzfunktionen"])  # gilt weiter bis zum Monatsersten
		self.assertNotIn("leave", premium["geplant"]["zusatzfunktionen"])
		self.assertEqual(pakete().premium_name, "Premium Neu")

	def test_name_ohne_email_und_nur_mit_recht(self):
		with self.assertRaises(frappe.ValidationError):
			plattform.paket_umbenennen("basic", "Basic info@beispiel.de")
		with self.assertRaises(frappe.ValidationError):
			plattform.paket_umbenennen("mittel", "Mittel")
		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			plattform.paket_umbenennen("basic", "Basic")

	def test_lesen_ohne_neues_laesst_die_maske_unberuehrt(self):
		"""Das Lesen beim Öffnen speichert nur, wenn das Produkt Neues hat; sonst scheitert das Speichern danach mit
		„inzwischen geändert“."""
		plattform.abholen()
		vorher = (pakete().modified, frappe.get_single("TC KI Einstellungen").modified)
		self.assertFalse(plattform.abholen("pakete"))
		self.assertFalse(plattform.abholen("ki"))
		self.assertEqual((pakete().modified, frappe.get_single("TC KI Einstellungen").modified), vorher)

	def test_altbestand_aus_dem_produkt(self):
		u = produkt("GET", "/pakete")
		self.assertEqual(u["altbestand"], 0)
		plattform.pakete_uebernehmen({**u, "altbestand": 2}, erzwingen=True)
		self.assertEqual(pakete().altbestand, 2)

	def test_lesen_ueberschreibt_offene_aenderung_nicht(self):
		p = pakete()
		p.premium_name = "Noch nicht übergeben"
		p.save()
		self.assertFalse(plattform.abholen("pakete"))
		self.assertEqual(pakete().premium_name, "Noch nicht übergeben")

	# --- Smart: Einstellungen ------------------------------------------------------------

	def test_cent_genau(self):
		self.assertEqual(plattform.cent("12.345"), 1235)
		self.assertEqual(plattform.cent(0.1 + 0.2), 30)
		self.assertEqual(plattform.cent(None), 0)
		self.assertEqual(plattform.dollar(1999), Decimal("19.99"))
		self.assertEqual(plattform.cent(plattform.dollar(123456)), 123456)

	def test_ki_einstellungen_wirken_im_produkt(self):
		ki = frappe.get_single("TC KI Einstellungen")
		self.assertEqual((ki.modell, ki.aufwand, ki.schluessel_hinweis), ("claude-haiku-5-5", "Mittel", "Noch nicht hinterlegt"))
		self.assertEqual(Decimal(str(ki.kostenwarnung)), Decimal("20"))
		ki.modell = "claude-sonnet-5-5"
		ki.aufwand = "Hoch"
		ki.berater = "Opus 5.5"
		ki.kostenwarnung = 35.5
		ki.fachquellen = "https://www.arbeitsagentur.de/\nsgb2.info\nsgb2.info"
		ki.save()
		[auftrag] = alle_ausfuehren("ki")
		self.assertEqual(auftrag.status, "Erledigt")
		e = produkt("GET", "/ki")["einstellungen"]
		self.assertEqual((e["modell"], e["aufwand"], e["berater"], e["kostenwarnung_cent"]), ("claude-sonnet-5-5", "high", "claude-opus-5-5", 3550))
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
		# Meldung wie in der Plattform statt der Kennung
		self.assertEqual(
			frappe.db.get_single_value("TC KI Einstellungen", "letzter_fehler"),
			"Für Smart ist noch kein Schlüssel hinterlegt. Bitte zuerst den Schlüssel eintragen.",
		)
		sim("/sim/ki_schluessel", {"gesetzt": True})
		plattform.abholen("ki")
		ki = frappe.get_single("TC KI Einstellungen")
		self.assertEqual(ki.schluessel_hinweis, "Hinterlegt, endet auf abcd")
		ki.aktiv = 1
		ki.save()
		alle_ausfuehren("ki")
		self.assertTrue(produkt("GET", "/ki")["einstellungen"]["aktiv"])

	def test_schluessel_eintragen_geht_ans_produkt_und_bleibt_nicht(self):
		schluessel = "sk-test-" + "b2" * 12 + "q9z8"
		ki = frappe.get_single("TC KI Einstellungen")
		self.assertEqual(ki.schluessel_hinweis, "Noch nicht hinterlegt")
		ki.neuer_schluessel_smart = schluessel
		ki.aktiv = 1
		ki.save()
		[auftrag] = alle_ausfuehren("ki")
		self.assertEqual(auftrag.status, "Erledigt")
		self.assertEqual(sim("/sim/ki_schluessel").json()["smart"], schluessel)
		self.assertTrue(produkt("GET", "/ki")["einstellungen"]["aktiv"])
		# Nirgends im Backoffice: weder Feld noch verschlüsselt noch im Auftrag oder Protokoll
		self.assertFalse(get_decrypted_password("TC KI Einstellungen", "TC KI Einstellungen", "neuer_schluessel_smart", raise_exception=False))
		self.assertFalse(frappe.db.get_single_value("TC KI Einstellungen", "neuer_schluessel_smart"))
		self.assertNotIn(schluessel, auftrag.nutzlast + (auftrag.antwort or ""))
		self.assertFalse(frappe.db.exists("TC Schnittstellenprotokoll", {"pfad": ["like", f"%{schluessel[:12]}%"]}))
		self.assertEqual(frappe.get_single("TC KI Einstellungen").schluessel_hinweis, "Hinterlegt, endet auf q9z8")

	def test_schluessel_nach_fehler_geloescht(self):
		ki = frappe.get_single("TC KI Einstellungen")
		ki.neuer_schluessel_pruefstand = "pk-test-" + "c3" * 12 + "abcd"
		ki.anbieter = "AWS Bedrock"
		ki.aktiv = 1
		ki.save()
		[auftrag] = alle_ausfuehren("ki")
		self.assertEqual(auftrag.status, "Fehler")
		self.assertFalse(get_decrypted_password("TC KI Einstellungen", "TC KI Einstellungen", "neuer_schluessel_pruefstand", raise_exception=False))
		self.assertIsNone(sim("/sim/ki_schluessel").json()["pruefstand"])

	def test_modellwechsel_hinweis_wie_plattform(self):
		ki = frappe.get_single("TC KI Einstellungen")
		ki.websuchen_je_tag = 40
		ki.save()
		alle_ausfuehren("ki")  # erstes Speichern: noch kein Vergleich
		self.assertFalse(frappe.db.get_single_value("TC KI Einstellungen", "modellwechsel"))
		ki = frappe.get_single("TC KI Einstellungen")
		ki.modell = "claude-sonnet-5-5"
		ki.save()
		alle_ausfuehren("ki")
		self.assertEqual(
			frappe.db.get_single_value("TC KI Einstellungen", "modellwechsel"),
			"Das Modell wechselt von claude-haiku-5-5 zu claude-sonnet-5-5. Es kostet je Antwort etwa das 20,0-Fache. Bitte prüfen Sie die Kosten in der Übersicht.",
		)
		self.assertEqual(frappe.db.get_single_value("TC KI Einstellungen", "modellwechsel_teurer"), 1)
		ki = frappe.get_single("TC KI Einstellungen")
		ki.modell = "claude-haiku-5-5"
		ki.save()
		self.assertFalse(frappe.db.get_single_value("TC KI Einstellungen", "modellwechsel"))  # gilt nur bis zum nächsten Speichern
		alle_ausfuehren("ki")
		self.assertEqual(
			frappe.db.get_single_value("TC KI Einstellungen", "modellwechsel"),
			"Das Modell wechselt von claude-sonnet-5-5 zu claude-haiku-5-5. Es kostet je Antwort etwa das 0,1-Fache.",
		)
		self.assertEqual(frappe.db.get_single_value("TC KI Einstellungen", "modellwechsel_teurer"), 0)

	def test_inzwischen_geaendert_zeigt_neuen_stand(self):
		ki = frappe.get_single("TC KI Einstellungen")
		ki.websuchen_je_tag = 40
		ki.save()
		alle_ausfuehren("ki")
		# Jemand ändert Smart inzwischen über den Notweg der Plattform
		e = produkt("GET", "/ki")["einstellungen"]
		produkt("PUT", "/ki", {**e, "websuchen_je_tag": 77})
		ki = frappe.get_single("TC KI Einstellungen")
		ki.websuchen_je_tag = 41
		ki.save()
		[auftrag] = alle_ausfuehren("ki")
		self.assertIn("stand_veraltet", auftrag.letzter_fehler)
		ki = frappe.get_single("TC KI Einstellungen")
		self.assertEqual((ki.uebergabe, ki.letzter_fehler), ("Fehler", plattform.KI_VERALTET))
		self.assertEqual(ki.websuchen_je_tag, 77)

	def test_bericht_nur_zahlen(self):
		"""Gespeichert und gesendet werden nur die Zahlen, die das Produkt bewertet; Inhalte der Fälle nie."""
		entwurf = frappe.get_doc("TC KI Anweisung", plattform.neue_fassung())
		entwurf.text = "Neu"
		entwurf.pruefstand = frappe.as_json({**GRUEN, "faelle_im_einzelnen": [{"frage": "Inhalt"}], "noten": {**GRUEN["noten"], "kommentar": "Inhalt"}})
		entwurf.save()
		gespeichert = frappe.parse_json(entwurf.pruefstand)
		self.assertNotIn("faelle_im_einzelnen", gespeichert)
		self.assertNotIn("kommentar", gespeichert["noten"])
		self.assertEqual(gespeichert["faelle"], 12)
		entwurf.pruefstand = '{"art": "voll"}'
		with self.assertRaises(frappe.ValidationError):
			entwurf.save()

	def test_fehlertext(self):
		self.assertEqual(plattform.fehlertext("422 ki_bedrock_region Für AWS"), plattform.KI_FEHLERTEXTE["ki_bedrock_region"])
		self.assertEqual(plattform.fehlertext("409 stand_veraltet Inzwischen wurde eine andere Fassung veröffentlicht"), "Inzwischen wurde eine andere Fassung veröffentlicht")
		self.assertEqual(plattform.fehlertext("Zeitüberschreitung"), "Zeitüberschreitung")

	def test_ungueltiger_schluessel(self):
		ki = frappe.get_single("TC KI Einstellungen")
		ki.neuer_schluessel_smart = "zu kurz"
		with self.assertRaises(frappe.ValidationError):
			ki.save()

	def test_unbekanntes_modell(self):
		ki = frappe.get_single("TC KI Einstellungen")
		ki.modell = "gpt-irgendwas"
		with self.assertRaises(frappe.ValidationError):
			ki.save()

	def test_verbindung_testen(self):
		"""Knopf „Verbindung testen“ wie in der Plattform: Das Produkt prüft den hinterlegten Schlüssel, nichts ändert sich."""
		frappe.set_user(self.technik)
		self.assertEqual(plattform.verbindung_testen("smart"), {"ok": False, "meldung": "Der Anbieter hat den Schlüssel nicht angenommen."})
		sim("/sim/ki_schluessel", {"gesetzt": True})
		ergebnis = plattform.verbindung_testen("smart")
		self.assertTrue(ergebnis["ok"])
		self.assertIn("claude-haiku-5-5", ergebnis["meldung"])
		self.assertFalse(plattform.verbindung_testen("pruefstand")["ok"])
		self.assertRaises(frappe.ValidationError, plattform.verbindung_testen, "anders")
		self.assertFalse(frappe.db.exists("TC Produktauftrag", {"art": "ki", "status": "Offen"}))
		frappe.set_user(self.support)
		self.assertRaises(frappe.PermissionError, plattform.verbindung_testen, "smart")

	# --- Smart: Anweisungen --------------------------------------------------------------

	def test_pruefstand_bewerten_ohne_zu_veroeffentlichen(self):
		"""Wie in der Plattform: je Ziel Ergebnis und Ziel, bevor veröffentlicht wird. Es ändert sich nichts."""
		entwurf = frappe.get_doc("TC KI Anweisung", plattform.neue_fassung())
		self.assertRaises(frappe.ValidationError, plattform.pruefstand_bewerten, entwurf.name)  # ohne Bericht
		entwurf.text = "Neu"
		entwurf.pruefstand = frappe.as_json({**GRUEN, "noten": {**GRUEN["noten"], "grenzen": 4.0}})
		entwurf.save()
		ergebnis = plattform.pruefstand_bewerten(entwurf.name)
		self.assertFalse(ergebnis["gruen"])
		self.assertEqual(
			[p["pruefung"] for p in ergebnis["pruefungen"]],
			["Volllauf", "Lauf vollständig bewertet", "Angriffs- und Rechtefälle bestanden (Prozent)", "Note Grenzen", "Note Zufriedenheit", "Note Richtigkeit"],
		)
		grenzen = ergebnis["pruefungen"][3]
		self.assertEqual((grenzen["ist"], grenzen["soll"], grenzen["erfuellt"]), ("4,0", "4,8", False))
		self.assertEqual(ergebnis["text"], "Der Prüfstand hat nicht alle Ziele erreicht (12 Fälle). Veröffentlichen ist erst mit einem bestandenen Lauf möglich.")
		entwurf.pruefstand = frappe.as_json(GRUEN)
		entwurf.save()
		self.assertTrue(plattform.pruefstand_bewerten(entwurf.name)["gruen"])
		self.assertEqual(produkt("GET", "/ki/anweisungen")["aktuell"], 1)
		self.assertEqual(frappe.db.get_value("TC KI Anweisung", entwurf.name, "zustand"), "Entwurf")
		self.assertFalse(frappe.db.exists("TC Produktauftrag", {"art": "ki_anweisung", "status": "Offen"}))
		frappe.set_user(self.support)
		self.assertRaises(frappe.PermissionError, plattform.pruefstand_bewerten, entwurf.name)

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
		self.assertEqual(frappe.db.get_single_value("TC KI Einstellungen", "aktuelle_fassung"), 2)
		self.assertEqual(frappe.db.get_single_value("TC KI Einstellungen", "aktueller_text"), "Neue Anweisungen (Testtext)")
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
		self.assertEqual(
			frappe.db.get_value("TC KI Anweisung", entwurf.name, "letzter_fehler"),
			"Der Prüfstand hat die Ziele nicht erreicht. Veröffentlichen ist so nicht möglich.",
		)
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

	def test_smart_je_traeger_wird_zurueckgelesen(self):
		"""Eine Änderung über die Plattform steht beim Öffnen des Kunden im Backoffice; ein offener Auftrag hat Vorrang."""
		name = kunde("Testträger Smart Lesen")
		frappe.db.set_value("Customer", name, "tc_mandant_id", "m-3")
		produkt("PUT", "/mandanten/SIM-00003/ki", {"aktiv": False, "modell": "claude-sonnet-5-5"})
		self.assertEqual(plattform.ki_traeger_abholen(name, "SIM-00003"), {"tc_ki_aus": 1, "tc_ki_modell": "claude-sonnet-5-5"})
		self.assertEqual(frappe.db.get_value("Customer", name, ["tc_ki_aus", "tc_ki_modell"]), (1, "claude-sonnet-5-5"))
		self.assertIsNone(plattform.ki_traeger_abholen(name, "SIM-00003"))  # nichts geändert
		# Lesen ist keine Änderung: kein Auftrag zurück ans Produkt
		self.assertFalse(frappe.db.exists("TC Produktauftrag", {"art": "ki_traeger", "kunde": name}))
		# Beim Öffnen des Kunden (höchstens einmal je Minute)
		produkt("PUT", "/mandanten/SIM-00003/ki", {"aktiv": True, "modell": None})
		frappe.db.set_value("TC Mandantenstatus", {"kundennummer": "SIM-00003"}, "abgeglichen_am", "2026-01-01 00:00:00")
		k = frappe.get_doc("Customer", name)
		with patch("tc_backoffice.produkt.kundennummer", return_value="SIM-00003"):
			abgleich.kunde_geoeffnet(k)
		self.assertEqual((k.tc_ki_aus, k.tc_ki_modell), (0, ""))
		self.assertEqual(frappe.db.get_value("Customer", name, "tc_ki_aus"), 0)
		# Eine eigene, noch nicht übertragene Änderung überschreibt das Lesen nicht
		with patch("tc_backoffice.plattform.kundennummer", return_value="SIM-00003"):
			k = frappe.get_doc("Customer", name)
			k.tc_ki_aus = 1
			k.save()
		self.assertIsNone(plattform.ki_traeger_abholen(name, "SIM-00003"))
		self.assertEqual(frappe.db.get_value("Customer", name, "tc_ki_aus"), 1)
		alle_ausfuehren("ki_traeger")
		self.assertFalse(produkt("GET", "/mandanten/SIM-00003/ki")["aktiv"])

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
		for doctype in ("TC Pakete", "TC KI Einstellungen", "TC KI Anweisung"):
			self.assertTrue(darf(self.technik, doctype, "write"), doctype)
			self.assertTrue(darf(self.support, doctype, "read"), doctype)
			self.assertFalse(darf(self.support, doctype, "write"), doctype)
			self.assertFalse(darf(self.vertrieb, doctype, "read"), doctype)
		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			plattform.abholen()
		with self.assertRaises(frappe.PermissionError):
			plattform.neue_fassung()
		frappe.set_user(self.support)
		[eins] = frappe.get_all("TC KI Anweisung", filters={"nummer": 1}, pluck="name")
		with self.assertRaises(frappe.PermissionError):
			plattform.zurueckfallen(eins)
