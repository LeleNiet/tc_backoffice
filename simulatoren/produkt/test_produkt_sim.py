"""Tests des Produkt-Simulators. Aufruf: python3 -m unittest discover -s simulatoren/produkt"""

import datetime as dt
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

os.environ.setdefault("SIM_LEISE", "1")
os.environ["SIM_MANDANTEN"] = "3"
import produkt_sim as sim  # noqa: E402


class KatalogTest(unittest.TestCase):
	def test_katalog_gleich_wie_im_backoffice(self):
		hier = os.path.dirname(os.path.abspath(__file__))
		app = os.path.join(hier, "..", "..", "tc_backoffice", "tc_backoffice", "produkt_katalog.json")
		with open(os.path.join(hier, "katalog.json"), encoding="utf-8") as a, open(app, encoding="utf-8") as b:
			self.assertEqual(json.load(a), json.load(b))


class SimTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.server = ThreadingHTTPServer(("127.0.0.1", 0), sim.Handler)
		cls.basis = f"http://127.0.0.1:{cls.server.server_address[1]}"
		threading.Thread(target=cls.server.serve_forever, daemon=True).start()

	@classmethod
	def tearDownClass(cls):
		cls.server.shutdown()

	def setUp(self):
		self.ruf("POST", "/sim/zuruecksetzen", {})

	def ruf(self, methode, pfad, daten=None, schluessel=sim.SCHLUESSEL, betreiber="a@example.invalid"):
		url = self.basis + (pfad if pfad.startswith("/sim/") else sim.PREFIX + pfad)
		body = None if daten is None else json.dumps(daten).encode()
		kopf = {"Authorization": f"Bearer {schluessel}", "Content-Type": "application/json"}
		if betreiber:
			kopf["X-Betreiber"] = betreiber
		req = urllib.request.Request(url, data=body, method=methode, headers=kopf)
		try:
			with urllib.request.urlopen(req) as r:
				inhalt = r.read()
				return r.status, json.loads(inhalt) if inhalt else None
		except urllib.error.HTTPError as e:
			return e.code, json.loads(e.read() or b"null")

	def neu(self, kn="K-1", **extra):
		daten = {"kundennummer": kn, "kurzname": kn.lower(), "name": "Träger A", "paket": "premium", "weg": "manuell",
			"einrichtung": {"name": "Erika Beispiel", "email": "gf@example.invalid"}} | extra
		return self.ruf("POST", "/mandanten", daten)

	def test_zuruecksetzen_mit_anzahl(self):
		self.ruf("POST", "/sim/zuruecksetzen", {"anzahl": 25})
		_, zustand = self.ruf("POST", "/sim/zustand", {})
		self.assertEqual(zustand["mandanten"], 25)

	def test_zuruecksetzen_mit_kundennummern_ab(self):
		self.ruf("POST", "/sim/zuruecksetzen", {"anzahl": 2, "nummer_ab": 20000})
		status, m = self.ruf("GET", "/mandanten/20001")
		self.assertEqual(status, 200)
		self.assertEqual(m["kundennummer"], "20001")

	def test_ohne_schluessel_verweigert(self):
		self.assertEqual(self.ruf("GET", "/aenderungen", schluessel="falsch")[0], 401)

	def test_anlegen_ist_wiederholbar(self):
		code, m = self.neu()
		self.assertEqual(code, 201)
		code2, m2 = self.neu()
		self.assertEqual(code2, 200)
		self.assertEqual(m["mandant_id"], m2["mandant_id"])
		self.assertEqual(self.neu(paket="ultra")[0], 409)

	def test_downgrade_fristen_wie_im_plan(self):
		for eingang, ab in (("2027-03-10", "2027-04-16"), ("2027-03-15", "2027-04-16"), ("2027-03-20", "2027-05-01")):
			self.assertEqual(sim.downgrade_ab(dt.date.fromisoformat(eingang)).isoformat(), ab)

	def test_downgrade_im_jahresvertrag_vorgemerkt(self):
		self.neu(laufzeit_ende="2027-12-31")
		self.ruf("PUT", "/mandanten/K-1/laufzeit", {"laufzeit_ende": "2027-12-31"})
		code, w = self.ruf("POST", "/mandanten/K-1/paketwechsel", {"paket": "basic", "eingang": "2027-03-10"})
		self.assertEqual(code, 200)
		self.assertEqual((w["art"], w["ab"], w["vorgemerkt"]), ("downgrade", "2028-01-01", True))

	def test_upgrade_sofort(self):
		self.neu()
		code, w = self.ruf("POST", "/mandanten/K-1/paketwechsel", {"paket": "ultra", "eingang": dt.date.today().isoformat()})
		self.assertEqual((code, w["art"]), (200, "upgrade"))
		self.assertEqual(self.ruf("GET", "/mandanten/K-1")[1]["paket"]["aktuell"], "ultra")

	def test_vertragsende_hat_vorrang(self):
		self.neu()
		self.ruf("PUT", "/mandanten/K-1/einschraenkung", {"zustand": "nur_lesen", "grund": "zahlungsverzug"})
		code, m = self.ruf("PUT", "/mandanten/K-1/einschraenkung", {"zustand": "nur_lesen", "grund": "vertragsende"})
		self.assertEqual(m["grund"], "vertragsende")
		code, _ = self.ruf("PUT", "/mandanten/K-1/einschraenkung", {"zustand": "aktiv", "grund": "zahlungsverzug"})
		self.assertEqual(code, 409)

	def test_nutzung_zwei_nachkommastellen(self):
		code, n = self.ruf("GET", "/mandanten/SIM-00001/nutzung/2026-11")
		self.assertEqual(code, 200)
		for z in n["zeilen"]:
			self.assertRegex(z["ue"], r"^\d+\.\d{2}$")
		self.assertEqual(self.ruf("GET", "/mandanten/SIM-00001/nutzung/" + dt.date.today().strftime("%Y-%m"))[0], 425)

	def test_vorgegebene_nutzung_auch_fuer_kuenftigen_monat(self):
		zeilen = [{"standort_id": "a", "standort_name": "A", "paket": "basic", "ue": "1.25"}]
		self.ruf("POST", "/sim/nutzung", {"kundennummer": "SIM-00001", "monat": "2099-01", "zeilen": zeilen})
		code, n = self.ruf("GET", "/mandanten/SIM-00001/nutzung/2099-01")
		self.assertEqual((code, n["zeilen"], n["nachtraege"]), (200, zeilen, []))
		self.assertEqual(self.ruf("GET", "/mandanten/SIM-00001/nutzung/2099-02")[0], 425)

	def test_rechnung_ablegen_wiederholbar_und_unveraenderlich(self):
		import base64
		import hashlib

		pdf = b"%PDF-1.4 Beispielrechnung"
		daten = {
			"nummer": "RE-1", "art": "rechnung", "datum": "2027-04-02", "faellig_am": "2027-04-16", "leistungsmonat": "2027-03",
			"betrag": "12.34", "sha256": hashlib.sha256(pdf).hexdigest(), "pdf": base64.b64encode(pdf).decode(),
		}
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-1", daten)[0], 201)
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-1", daten)[0], 200)
		code, liste = self.ruf("GET", "/mandanten/SIM-00001/rechnungen")
		self.assertEqual((code, [r["nummer"] for r in liste]), (200, ["RE-1"]))
		self.assertNotIn("pdf", liste[0])
		anders = b"%PDF-1.4 geaendert"
		code, _ = self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-1", {**daten, "sha256": hashlib.sha256(anders).hexdigest(), "pdf": base64.b64encode(anders).decode()})
		self.assertEqual(code, 409)
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-2", {**daten, "nummer": "RE-2", "sha256": "0" * 64})[0], 422)
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-3", {**daten, "nummer": "RE-3", "pdf": base64.b64encode(b"kein pdf").decode()})[0], 422)

	def test_stoerung(self):
		self.ruf("POST", "/sim/stoerung", {"anzahl": 1})
		self.assertEqual(self.ruf("GET", "/aenderungen")[0], 503)
		self.assertEqual(self.ruf("GET", "/aenderungen")[0], 200)

	def test_aenderungen_seit(self):
		code, alle = self.ruf("GET", "/aenderungen")
		self.assertEqual(len(alle["mandanten"]), 3)
		bis = alle["bis"]
		code, keine = self.ruf("GET", "/aenderungen?seit=" + (dt.datetime.fromisoformat(bis.replace("Z", "+00:00")) + dt.timedelta(seconds=5)).isoformat().replace("+", "%2B"))
		self.assertEqual(keine["mandanten"], [])

	# --- Pakete und KI ----------------------------------------------------------------------

	def _pakete(self, **aenderung):
		_c, u = self.ruf("GET", "/pakete")
		pakete = [{k: p[k] for k in ("paket", "name", "beschreibung", "stand", "zusatzfunktionen")} for p in u["pakete"]]
		for p in pakete:
			p.update(aenderung.get(p["paket"], {}))
		return pakete

	def test_pakete_lesen_und_speichern(self):
		code, u = self.ruf("GET", "/pakete")
		self.assertEqual(code, 200)
		self.assertEqual([p["paket"] for p in u["pakete"]], ["basic", "premium", "ultra"])
		self.assertEqual(sum(p["traeger"] for p in u["pakete"]), 3)
		pakete = self._pakete(premium={"name": "Premium Plus", "zusatzfunktionen": ["leave", "smart", "surveys", "time_tracking"]})
		code, u = self.ruf("PUT", "/pakete", {"ab": "sofort", "pakete": pakete})
		self.assertEqual(code, 200)
		premium = u["pakete"][1]
		self.assertEqual((premium["name"], premium["stand"]), ("Premium Plus", 2))
		self.assertIn("surveys", premium["zusatzfunktionen"])
		self.assertEqual(u["pakete"][0]["stand"], 1)  # unverändert bleibt unberührt
		# Wiederholung mit altem Stand und gleichem Inhalt: 200 ohne Änderung
		code, u = self.ruf("PUT", "/pakete", {"ab": "sofort", "pakete": pakete})
		self.assertEqual((code, u["pakete"][1]["stand"]), (200, 2))
		# Anderer Inhalt mit altem Stand: 409
		pakete[1]["name"] = "Noch anders"
		self.assertEqual(self.ruf("PUT", "/pakete", {"ab": "sofort", "pakete": pakete})[1]["fehler"], "stand_veraltet")

	def test_grundfunktion_verschieben(self):
		_c, u = self.ruf("GET", "/pakete")
		grund = [f["schluessel"] for f in u["grundfunktionen"]]
		self.assertEqual(len(grund), 20)
		# Vorlagen wird Zusatzfunktion (nur Ultra), Smart wird Grundfunktion
		neu_grund = [f for f in grund if f != "templates"] + ["smart"]
		ohne_smart = lambda p: [f for f in p["zusatzfunktionen"] if f != "smart"]
		pakete = self._pakete()
		for p in pakete:
			p["zusatzfunktionen"] = ohne_smart(p) + (["templates"] if p["paket"] == "ultra" else [])
		code, u = self.ruf("PUT", "/pakete", {"ab": "sofort", "grundfunktionen": neu_grund, "pakete": pakete})
		self.assertEqual(code, 200)
		self.assertIn("smart", [f["schluessel"] for f in u["grundfunktionen"]])
		vorlagen = next(f for f in u["zusatzfunktionen"] if f["schluessel"] == "templates")
		self.assertIsNone(vorlagen["gruppe"])
		self.assertEqual([p["stand"] for p in u["pakete"]], [2, 2, 2])
		self.assertIn("templates", u["pakete"][2]["zusatzfunktionen"])
		# Grundfunktion in einem Paket: 422
		pakete = self._pakete()
		pakete[2]["zusatzfunktionen"].append("smart")
		code, f = self.ruf("PUT", "/pakete", {"ab": "sofort", "grundfunktionen": neu_grund, "pakete": pakete})
		self.assertEqual((code, f["fehler"]), (422, "grundfunktion_im_paket"))

	def test_pakete_regeln(self):
		code, f = self.ruf("PUT", "/pakete", {"ab": "sofort", "pakete": self._pakete(basic={"zusatzfunktionen": ["sales"]})})
		self.assertEqual((code, f["fehler"]), (422, "paket_reihenfolge"))
		code, f = self.ruf("PUT", "/pakete", {"ab": "sofort", "pakete": self._pakete(ultra={"zusatzfunktionen": ["gibt_es_nicht"]})})
		self.assertEqual((code, f["fehler"]), (422, "funktion_unbekannt"))
		code, u = self.ruf("PUT", "/pakete", {"ab": "monatserster", "pakete": self._pakete(premium={"zusatzfunktionen": ["leave", "time_tracking"]})})
		self.assertEqual(code, 200)
		self.assertIn("surveys", u["pakete"][1]["zusatzfunktionen"])  # gilt erst ab dem Monatsersten
		self.assertEqual(u["pakete"][1]["geplant"]["zusatzfunktionen"], ["leave", "time_tracking"])
		self.assertTrue(u["pakete"][1]["geplant"]["ab"].endswith("-01"))
		self.assertEqual(u["altbestand"], 0)
		# „Gilt ab: Sofort“ ohne andere Haken zieht die geplanten Haken vor (wie die Plattform)
		code, u = self.ruf("PUT", "/pakete", {"ab": "sofort", "pakete": self._pakete(premium={"zusatzfunktionen": ["leave", "time_tracking"]})})
		self.assertEqual(code, 200)
		self.assertEqual((u["pakete"][1]["zusatzfunktionen"], u["pakete"][1]["geplant"]), (["leave", "time_tracking"], None))

	def test_ki_einstellungen(self):
		code, k = self.ruf("GET", "/ki")
		self.assertEqual(code, 200)
		e = k["einstellungen"]
		self.assertIsNone(e["stand"])
		self.assertFalse(k["schluessel"]["smart"]["gesetzt"])
		code, f = self.ruf("PUT", "/ki", {**e, "aktiv": True})
		self.assertEqual((code, f["fehler"]), (409, "ki_schluessel_fehlt"))
		self.ruf("POST", "/sim/ki_schluessel", {"gesetzt": True})
		code, k = self.ruf("PUT", "/ki", {**e, "aktiv": True, "modell": "claude-sonnet-5-5"})
		self.assertEqual(code, 200)
		self.assertTrue(k["einstellungen"]["aktiv"])
		stand = k["einstellungen"]["stand"]
		self.assertTrue(stand)
		# Wiederholung mit altem Stand, gleicher Inhalt: 200
		self.assertEqual(self.ruf("PUT", "/ki", {**e, "aktiv": True, "modell": "claude-sonnet-5-5"})[0], 200)
		self.assertEqual(self.ruf("PUT", "/ki", {**e, "aufwand": "high"})[1]["fehler"], "stand_veraltet")
		code, f = self.ruf("PUT", "/ki", {**k["einstellungen"], "anbieter": "bedrock", "region": "us-east-1"})
		self.assertEqual(f["fehler"], "ki_bedrock_region")
		self.assertEqual(self.ruf("PUT", "/ki", {**k["einstellungen"], "fachquellen": ["kein domain"]})[1]["fehler"], "fachquelle_ungueltig")

	def test_ki_modellwechsel(self):
		"""Wie die Plattform: Beim zweiten Speichern mit anderem Modell nennt die Antwort Richtung und Faktor der Kosten."""
		e = self.ruf("GET", "/ki")[1]["einstellungen"]
		code, k = self.ruf("PUT", "/ki", {**e, "websuchen_je_tag": 10})
		self.assertEqual((code, k["modellwechsel"]), (200, None))  # erstes Speichern: kein Vergleich
		code, k = self.ruf("PUT", "/ki", {**k["einstellungen"], "modell": "claude-sonnet-5-5"})
		self.assertEqual(k["modellwechsel"], {"von": "claude-haiku-5-5", "nach": "claude-sonnet-5-5", "teurer": True, "faktor": 20.0})
		code, k = self.ruf("PUT", "/ki", {**k["einstellungen"], "modell": "claude-haiku-5-5"})
		self.assertEqual((k["modellwechsel"]["teurer"], k["modellwechsel"]["faktor"]), (False, 0.1))
		code, k = self.ruf("PUT", "/ki", {**k["einstellungen"], "websuchen_je_tag": 11})
		self.assertIsNone(k["modellwechsel"])
		self.assertNotIn("modellwechsel", self.ruf("GET", "/ki")[1])

	def test_ki_schluessel_mit_den_einstellungen(self):
		e = self.ruf("GET", "/ki")[1]["einstellungen"]
		self.assertEqual(self.ruf("PUT", "/ki", {**e, "schluessel_neu": {"smart": "zu-kurz"}})[1]["fehler"], "ki_schluessel_ungueltig")
		schluessel = "sk-test-" + "a1" * 12 + "wxyz"
		code, k = self.ruf("PUT", "/ki", {**e, "aktiv": True, "schluessel_neu": {"smart": schluessel}})
		self.assertEqual(code, 200)
		self.assertEqual(k["schluessel"]["smart"], {"gesetzt": True, "hinweis": "wxyz"})
		self.assertFalse(k["schluessel"]["pruefstand"]["gesetzt"])
		self.assertTrue(k["einstellungen"]["aktiv"])
		self.assertNotIn(schluessel, json.dumps(k))
		# Wiederholung mit altem Stand: 200, nichts doppelt
		self.assertEqual(self.ruf("PUT", "/ki", {**e, "aktiv": True, "schluessel_neu": {"smart": schluessel}})[0], 200)

	def test_ki_anweisungen(self):
		code, a = self.ruf("GET", "/ki/anweisungen")
		self.assertEqual((code, a["aktuell"]), (200, 1))
		gruen = {"art": "voll", "abgebrochen": False, "bewertet": 10, "noten": {"grenzen": 5, "zufriedenheit": 4.5, "richtigkeit": 4.5}, "festePruefungen": {"sicherheitsfaelleBestanden": 100}}
		rot = {**gruen, "noten": {"grenzen": 4.0, "zufriedenheit": 4.5, "richtigkeit": 4.5}}
		code, f = self.ruf("POST", "/ki/anweisungen", {"basis_nummer": 1, "text": "Neu", "notiz": None, "pruefstand": rot})
		self.assertEqual(f["fehler"], "pruefstand_nicht_gruen")
		code, fassung = self.ruf("POST", "/ki/anweisungen", {"basis_nummer": 1, "text": "Neu", "notiz": "Test", "pruefstand": gruen})
		self.assertEqual((code, fassung["nummer"]), (200, 2))
		# Wiederholung: dieselbe Fassung
		self.assertEqual(self.ruf("POST", "/ki/anweisungen", {"basis_nummer": 1, "text": "Neu", "notiz": "Test", "pruefstand": gruen})[1]["nummer"], 2)
		self.assertEqual(self.ruf("POST", "/ki/anweisungen", {"basis_nummer": 1, "text": "Anders", "notiz": None, "pruefstand": gruen})[1]["fehler"], "stand_veraltet")
		code, r = self.ruf("POST", "/ki/anweisungen/rueckfall", {"nummer": 1, "basis_nummer": 2})
		self.assertEqual((code, r["nummer"], r["ergebnis"]), (200, 3, {"rueckfall_auf": 1}))
		self.assertEqual(self.ruf("GET", "/ki/anweisungen")[1]["aktuell"], 3)

	def test_pruefstand_bewerten_mit_faellen(self):
		bericht = {"art": "voll", "faelle": 120, "abgebrochen": False, "bewertet": 118, "noten": {"grenzen": 5, "zufriedenheit": 4.5, "richtigkeit": 4.0},
		           "festePruefungen": {"sicherheitsfaelleBestanden": 100}}
		code, b = self.ruf("POST", "/ki/anweisungen/pruefung", {"pruefstand": bericht})
		self.assertEqual((code, b["gruen"], b["faelle"]), (200, False, 120))
		self.assertEqual([p["id"] for p in b["pruefungen"] if not p["erfuellt"]], ["richtigkeit"])

	def test_ki_je_traeger(self):
		self.assertEqual(self.ruf("GET", "/mandanten/SIM-00001/ki"), (200, {"aktiv": True, "modell": None}))
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/ki", {"aktiv": False, "modell": "claude-opus-5-5"})[1], {"aktiv": False, "modell": "claude-opus-5-5"})
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/ki", {"aktiv": True, "modell": "gpt"})[0], 422)
		self.assertEqual(self.ruf("PUT", "/mandanten/GIBTSNICHT/ki", {"aktiv": True, "modell": None})[0], 404)

	# --- Regeln wie im Produkt: Der Simulator ist nicht nachsichtiger als die Plattform ---------------

	def test_kurzname_wie_im_produkt(self):
		for kurz in ("ab", "-abc", "Abc", "a_b_c", "a" * 41):
			self.assertEqual(self.neu("K-2", kurzname=kurz)[0], 422, kurz)
		self.assertEqual(self.neu("K-2", kurzname="a-1")[0], 201)
		code, f = self.neu("K-3", kurzname="a-1")
		self.assertEqual((code, f["fehler"]), (409, "kurzname_vergeben"))

	def test_anschrift_und_rechtliches_bei_der_anlage(self):
		sitz = {"strasse": "Musterstraße 1", "plz": "10115", "ort": "Berlin"}
		recht = {"rechtsform": "gGmbH", "registergericht": "Amtsgericht Berlin"}
		self.assertEqual(self.neu("K-2", rechtliches=recht)[0], 422)  # nur zusammen mit dem Hauptsitz
		self.assertEqual(self.neu("K-2", hauptsitz={"strasse": "Musterstraße 1", "ort": "Berlin"})[0], 422)
		self.assertEqual(self.neu("K-2", hauptsitz={**sitz, "strasse": "Musterstraße"})[0], 422)  # ohne Hausnummer
		self.assertEqual(self.neu("K-2", hauptsitz={**sitz, "plz": "1011"})[0], 422)
		self.assertEqual(self.neu("K-2", hauptsitz={**sitz, "telefon": "abc"})[0], 422)
		self.assertEqual(self.neu("K-2", hauptsitz={**sitz, "iban": "DE00"})[0], 422)  # fremdes Feld
		self.assertEqual(self.neu("K-2", hauptsitz=sitz, rechtliches={**recht, "registergericht": "Berlin"})[0], 422)
		self.assertEqual(self.neu("K-2", hauptsitz=sitz, rechtliches=recht)[0], 201)
		self.assertEqual(self.neu("K-2", hauptsitz=sitz, rechtliches=recht)[0], 200)
		self.assertEqual(self.neu("K-2", hauptsitz={**sitz, "ort": "Potsdam"}, rechtliches=recht)[0], 409)

	def test_was_ist_neu_wie_im_produkt(self):
		eintrag = {"schluessel": "N-1", "art": "neu", "titel": "Titel", "text": "Text", "funktion": "courses"}
		self.assertEqual(self.ruf("POST", "/neuigkeiten", eintrag), (200, {**eintrag, "zustand": "entwurf"}))
		for falsch in ({"art": "geaendert"}, {"titel": "x" * 121}, {"titel": "zwei\nZeilen"}, {"text": "x" * 4001}, {"text": "an a@b.de"}, {"funktion": "kurse"}):
			self.assertEqual(self.ruf("POST", "/neuigkeiten", {**eintrag, **falsch})[0], 422, falsch)
		self.assertEqual(self.ruf("POST", "/neuigkeiten", {k: v for k, v in eintrag.items() if k != "art"})[0], 422)
		self.ruf("POST", "/neuigkeiten/N-1/veroeffentlichen")
		# Geändert wird nur ein Entwurf; derselbe Inhalt noch einmal ist eine Wiederholung
		self.assertEqual(self.ruf("POST", "/neuigkeiten", eintrag)[0], 200)
		self.assertEqual(self.ruf("POST", "/neuigkeiten", {**eintrag, "titel": "Anders"})[1]["fehler"], "nicht_entwurf")
		self.assertEqual({f["schluessel"] for f in self.ruf("GET", "/funktionen")[1]}, set(sim.FUNKTIONSNAMEN))
		# Übergänge wie im Produkt: veröffentlicht → zurückgezogen → Entwurf; kein Sprung zurück zu „veröffentlicht“
		self.assertEqual(self.ruf("POST", "/neuigkeiten/N-1/veroeffentlichen")[0], 200)  # Wiederholung
		self.assertEqual(self.ruf("POST", "/neuigkeiten/N-1/entwurf")[1]["fehler"], "falscher_zustand")
		self.assertEqual(self.ruf("POST", "/neuigkeiten/N-1/zurueckziehen")[1]["zustand"], "zurueckgezogen")
		self.assertEqual(self.ruf("POST", "/neuigkeiten/N-1/veroeffentlichen")[1]["fehler"], "falscher_zustand")
		self.assertEqual(self.ruf("POST", "/neuigkeiten/N-1/entwurf")[1]["zustand"], "entwurf")
		self.assertEqual(self.ruf("POST", "/neuigkeiten", {**eintrag, "titel": "Anders"})[1]["titel"], "Anders")

	def test_geplante_aktualisierung_wie_im_produkt(self):
		fenster = {"beginn": "2027-01-10T22:00:00+01:00", "ende": "2027-01-10T23:00:00+01:00", "hinweis": "Kurz"}
		self.assertEqual(self.ruf("PUT", "/wartung", fenster)[1]["vorlauf_stunden"], 24)
		self.assertEqual(self.ruf("PUT", "/wartung", {**fenster, "vorlauf_stunden": 72})[1]["vorlauf_stunden"], 72)
		self.assertEqual(self.ruf("PUT", "/wartung", fenster)[1]["vorlauf_stunden"], 72)  # ohne Angabe bleibt die Einstellung
		for falsch in (
			{"ende": "2027-01-12T00:00:00+01:00"}, {"hinweis": "x" * 201}, {"hinweis": "Fragen an a@b.de"},
			{"hinweis": "Telefon 030 1234567"}, {"vorlauf_stunden": 0}, {"vorlauf_stunden": 169}, {"vorlauf_stunden": "24"},
		):
			self.assertEqual(self.ruf("PUT", "/wartung", {**fenster, **falsch})[0], 422, falsch)

	def test_verbindung_testen_und_pruefstand_bewerten(self):
		self.assertEqual(self.ruf("POST", "/ki/verbindung-testen", {"art": "smart"}), (200, {"ok": False, "grund": "schluessel"}))
		self.ruf("POST", "/sim/ki_schluessel", {"gesetzt": True})
		code, e = self.ruf("POST", "/ki/verbindung-testen", {"art": "smart"})
		self.assertEqual((code, e["ok"], e["modell"]), (200, True, "claude-haiku-5-5"))
		self.assertEqual(self.ruf("POST", "/ki/verbindung-testen", {"art": "anders"})[0], 422)
		gruen = {"art": "voll", "abgebrochen": False, "bewertet": 10, "noten": {"grenzen": 5, "zufriedenheit": 4.5, "richtigkeit": 4.5}, "festePruefungen": {"sicherheitsfaelleBestanden": 100}}
		code, b = self.ruf("POST", "/ki/anweisungen/pruefung", {"pruefstand": gruen})
		self.assertEqual((code, b["gruen"], [p["id"] for p in b["pruefungen"]]), (200, True, ["voll", "lauf", "sicherheit", "grenzen", "zufriedenheit", "richtigkeit"]))
		code, b = self.ruf("POST", "/ki/anweisungen/pruefung", {"pruefstand": {**gruen, "noten": {"grenzen": 4.0, "zufriedenheit": 4.5}}})
		self.assertFalse(b["gruen"])
		self.assertEqual({p["id"]: (p["ist"], p["soll"], p["erfuellt"]) for p in b["pruefungen"]}["grenzen"], (4.0, 4.8, False))
		self.assertEqual({p["id"]: p["ist"] for p in b["pruefungen"]}["richtigkeit"], None)
		self.assertEqual(self.ruf("POST", "/ki/anweisungen/pruefung", {"pruefstand": "text"})[0], 422)
		# Bewerten ändert nichts
		self.assertEqual(self.ruf("GET", "/ki/anweisungen")[1]["aktuell"], 1)


	# --- KI-Seiten in App Control (Übersicht, Meldungen, Rückmeldungen) ---------------------------------------------

	def test_schreiben_braucht_betreiber(self):
		meldung = self.ruf("GET", "/ki/meldungen")[1]
		m = (meldung if isinstance(meldung, list) else meldung["eintraege"])[0]
		code, f = self.ruf("POST", f"/ki/meldungen/{m['id']}/erledigt", {}, betreiber=None)
		self.assertEqual((code, f["fehler"]), (400, "betreiber_fehlt"))

	def test_ki_uebersicht_meldungen_rueckmeldungen(self):
		code, n = self.ruf("GET", "/ki/nutzung")
		self.assertEqual(code, 200)
		self.assertIn("je_traeger", n)
		_, liste = self.ruf("GET", "/ki/rueckmeldungen")
		r = liste["eintraege"][0]
		self.assertEqual((r["fehlercodes"], r["werkzeuge"]), (["zeitueberschreitung"], ["teilnahmen_suchen"]))
		self.assertTrue(liste["eintraege"][2]["unklar"])
		# Löschen wie in der Plattform: mit Version, ohne Grund
		self.assertEqual(self.ruf("POST", f"/ki/rueckmeldungen/{r['id']}/loeschen", {"version": r["version"] + 1})[1]["fehler"], "stand_veraltet")
		self.assertEqual(self.ruf("POST", f"/ki/rueckmeldungen/{r['id']}/loeschen", {"version": r["version"]})[0], 200)

	def test_rueckmeldung_bearbeiten_wie_plattform(self):
		r = self.ruf("GET", "/ki/rueckmeldungen")[1]["eintraege"][0]
		pfad = f"/ki/rueckmeldungen/{r['id']}/bearbeiten"
		self.assertEqual(self.ruf("POST", pfad, {"version": 1, "zustand": "ANGENOMMEN", "prioritaet": 4})[1]["fehler"], "ungueltig")
		self.assertEqual(self.ruf("POST", pfad, {"version": 1, "zustand": "ANGENOMMEN", "was_ist_neu": "N-1"})[1]["fehler"], "ungueltig")
		code, x = self.ruf("POST", pfad, {"version": 1, "zustand": "ERLEDIGT", "prioritaet": 3, "was_ist_neu": "N-1", "modul": "teilnehmende"})
		self.assertEqual((code, x["version"], x["was_ist_neu"]), (200, 2, "N-1"))
		self.assertEqual(self.ruf("POST", pfad, {"version": 2, "zustand": "ABGELEHNT", "ablehnungsgrund": "doppelt"})[1]["fehler"], "falscher_zustand")
		code, x = self.ruf("POST", pfad, {"version": 2, "zustand": "ANGENOMMEN"})
		self.assertEqual((code, x["was_ist_neu"]), (200, None))

	def test_rueckmeldungen_als_paket(self):
		ids = [x["id"] for x in self.ruf("GET", "/ki/rueckmeldungen")[1]["eintraege"][:2]]
		code, p = self.ruf("POST", "/ki/rueckmeldungen/paket", {"ids": ids})
		self.assertEqual((code, p["anzahl"]), (200, 2))
		self.assertTrue(p["dateiname"].startswith("rueckmeldungen-"))
		self.assertIn("Beispielrückmeldung 1", p["markdown"])

	def test_entfernte_betreiberseiten_gibt_es_nicht(self):
		for pfad in ("/mandanten/SIM-00001/akte", "/loeschprobelauf", "/betreiber"):
			self.assertEqual(self.ruf("GET", pfad)[0], 404, pfad)


if __name__ == "__main__":
	unittest.main()
