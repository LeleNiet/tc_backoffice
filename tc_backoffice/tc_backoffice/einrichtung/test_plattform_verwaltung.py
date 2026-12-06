"""Plattform-Steuerung in App Control (KI-Seiten und Nutzung) gegen den Simulator."""

import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import abgleich, plattform_verwaltung, produkt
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

	def _einstellen(self, **werte):
		doc = frappe.get_single("TC Einstellungen")
		doc.update(werte)
		doc.save()

	def _grund(self) -> str:
		with self.assertRaises(plattform_verwaltung.ProduktNichtVerbunden) as fall:
			plattform_verwaltung.ki_uebersicht()
		return str(fall.exception)

	def test_produkt_nicht_verbunden(self):
		"""Ohne Gegenseite (Testserver ohne Simulator) nennen die Seiten den Grund statt „Das hat nicht geklappt“."""
		self._einstellen(produkt_aktiv=0)
		self.assertIn("ausgeschaltet", self._grund())
		self._einstellen(produkt_aktiv=1, produkt_url="")
		self.assertIn("keine Adresse des Produkts", self._grund())
		self._einstellen(produkt_url="http://127.0.0.1:9/api/betreiber/v1")
		self.assertIn("http://127.0.0.1:9/api/betreiber/v1 antwortet kein Produkt", self._grund())
		# Einstellungen zeigen den zuletzt gelesenen Stand mit dem Grund
		self.assertIn("antwortet kein Produkt", plattform_verwaltung.ki_einstellungen()["nicht_verbunden"])
		self._einstellen(produkt_url=SIM + "/api/betreiber/v1")
		self.assertIsNone(plattform_verwaltung.ki_einstellungen()["nicht_verbunden"])
		with patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "falsch"}):
			self.assertIn("Schlüssel des Dienstkontos abgelehnt", self._grund())
		# Fachliche Fehler bleiben, wie sie sind
		self.assertIsNone(produkt.nicht_verbunden(produkt.ProduktFehler(409, "falscher_zustand", "")))
		self.assertIn("noch nicht an", produkt.nicht_verbunden(produkt.ProduktFehler(404, "fehler", "")))
		self.assertIsNone(produkt.nicht_verbunden(produkt.ProduktFehler(404, "unbekannt", "")))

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
		self.assertEqual((r["fehlercodes"], r["werkzeuge"]), (["zeitueberschreitung"], ["teilnahmen_suchen"]))
		neu = plattform_verwaltung.rueckmeldung_speichern(r["id"], r["version"], "ANGENOMMEN", prioritaet=2, was_ist_neu="egal", modul="Teilnehmende")
		# Wie in der Plattform: „Was ist neu?“ nur bei Erledigt, Bereich klein geschrieben
		self.assertEqual((neu["zustand"], neu["prioritaet"], neu["was_ist_neu"], neu["modul"]), ("ANGENOMMEN", 2, None, "teilnehmende"))
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_speichern(r["id"], r["version"], "ERLEDIGT")  # veraltete Version
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_speichern(r["id"], neu["version"], "ABGELEHNT")  # ohne Grund
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_speichern(r["id"], neu["version"], "ANGENOMMEN", prioritaet=4)  # Plattform: 1 bis 3
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_speichern(r["id"], neu["version"], "ZURUECKGEZOGEN")
		paket = plattform_verwaltung.rueckmeldungen_paket([r["id"], r["id"]])
		self.assertEqual(paket["anzahl"], 1)
		self.assertTrue(paket["dateiname"].startswith("rueckmeldungen-"))
		self.assertIn("Beispielrückmeldung 1", paket["markdown"])
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_loeschen(r["id"], neu["version"] + 1)
		plattform_verwaltung.rueckmeldung_loeschen(r["id"], neu["version"])
		self.assertNotIn(r["id"], [x["id"] for x in plattform_verwaltung.rueckmeldungen()["eintraege"]])

	def test_rueckmeldung_falscher_zustand_mit_text_der_plattform(self):
		r = plattform_verwaltung.rueckmeldungen()["eintraege"][0]
		erledigt = plattform_verwaltung.rueckmeldung_speichern(r["id"], r["version"], "ERLEDIGT")
		with self.assertRaises(frappe.ValidationError) as fehler:
			plattform_verwaltung.rueckmeldung_speichern(r["id"], erledigt["version"], "ABGELEHNT", ablehnungsgrund="doppelt")
		self.assertIn("Das war bereits erledigt.", str(fehler.exception))

	def test_rueckmeldung_mit_eintrag_was_ist_neu(self):
		neuigkeit = frappe.get_doc({"doctype": "TC Neuigkeit", "art": "Neu", "titel": "Testeintrag Filter", "text": "Neu ist der Filter."}).insert()
		frappe.db.set_value("TC Neuigkeit", neuigkeit.name, "stand_im_produkt", "1")
		d = plattform_verwaltung.rueckmeldungen()
		self.assertIn(neuigkeit.name, [n["name"] for n in d["neuigkeiten"]])
		r = d["eintraege"][1]
		x = plattform_verwaltung.rueckmeldung_speichern(r["id"], r["version"], "ERLEDIGT", was_ist_neu=neuigkeit.name)
		self.assertEqual(x["was_ist_neu"], neuigkeit.name)
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_speichern(r["id"], x["version"], "ERLEDIGT", was_ist_neu="gibt-es-nicht")

	def test_pruefstand_pruefen_ohne_zu_speichern(self):
		bericht = {"art": "voll", "faelle": 40, "abgebrochen": False, "bewertet": 40, "noten": {"grenzen": 5, "zufriedenheit": 4.5, "richtigkeit": 4.5},
		           "festePruefungen": {"sicherheitsfaelleBestanden": 100}, "faelle_im_einzelnen": [{"frage": "Inhalt bleibt draußen"}]}
		e = plattform_verwaltung.pruefstand_pruefen(frappe.as_json(bericht))
		self.assertTrue(e["gruen"])
		self.assertEqual(e["text"], "Der Prüfstand hat alle Ziele erreicht (40 Fälle). Sie können veröffentlichen.")
		self.assertEqual([(p["ist"], p["soll"]) for p in e["pruefungen"]][:4], [("Ja", "Ja"), ("Ja", "Ja"), ("100", "100"), ("5", "4,8")])
		self.assertFalse(frappe.db.exists("TC KI Anweisung", {"zustand": "Entwurf"}))
		with self.assertRaises(frappe.ValidationError) as fehler:
			plattform_verwaltung.pruefstand_pruefen('{"art": "voll"}')
		self.assertIn("Dieser Bericht lässt sich nicht lesen.", str(fehler.exception))
		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			plattform_verwaltung.pruefstand_pruefen(frappe.as_json(bericht))

	def test_ki_uebergabe(self):
		frappe.db.set_single_value("TC KI Einstellungen", {"uebergabe": "Fehler", "letzter_fehler": "Text"})
		self.assertEqual(plattform_verwaltung.ki_uebergabe()["letzter_fehler"], "Text")
		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			plattform_verwaltung.ki_uebergabe()

	# --- Nutzung ---------------------------------------------------------------------------

	def test_nutzung(self):
		d = plattform_verwaltung.nutzung()
		self.assertEqual(d["summe"]["traeger"], len(d["zeilen"]))
		self.assertGreater(d["summe"]["mitarbeitende"], 0)

	def test_nutzung_ohne_namen(self):
		"""Wie die Plattform: ohne Namen und Kurzname heißt die Zeile „Unbekannter Träger“."""
		name = frappe.get_doc({"doctype": "TC Mandantenstatus", "kundennummer": "KD-99991", "mitarbeitende": 1}).insert(ignore_permissions=True).name
		zeile = next(z for z in plattform_verwaltung.nutzung()["zeilen"] if z.name == name)
		self.assertEqual(zeile.traeger, "Unbekannter Träger")
