"""Vertragstest: Vertrag, Simulator und Backoffice passen zusammen.

Geprüft wird in drei Richtungen, damit keine Schnittstelle vergessen wird:

1. Jeder Aufruf des Vertrags (`docs/schnittstelle/produkt.openapi.yaml`) wird vom Simulator beantwortet,
   mit einem im Vertrag genannten Status und einer Antwort in der Form des Vertrags.
2. Jeder Aufruf, den das Backoffice absetzt (aus dem Quelltext gelesen), steht im Vertrag.
3. Jeder Aufruf des Vertrags wird vom Backoffice benutzt oder steht unten ausdrücklich als „bewusst ungenutzt“.

Dazu: Jede Auftragsart der Warteschlange steht in der Auswahl des DocTypes „TC Produktauftrag“.

Aufruf: python3 -m unittest discover -s simulatoren/produkt -t simulatoren/produkt
"""

import ast
import base64
import datetime as dt
import hashlib
import json
import os
import re
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import yaml

os.environ.setdefault("SIM_LEISE", "1")
os.environ["SIM_MANDANTEN"] = "3"
import produkt_sim as sim  # noqa: E402

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.normpath(os.path.join(HIER, "..", ".."))
APP = os.path.join(WURZEL, "tc_backoffice", "tc_backoffice")
METHODEN = ("get", "post", "put", "delete", "patch")

# Aufrufe des Vertrags, die das Backoffice bewusst nicht absetzt. Jeder Eintrag braucht einen Grund;
# ein neuer Aufruf im Vertrag ohne Benutzer im Backoffice lässt diesen Test scheitern.
BEWUSST_UNGENUTZT = {
	("GET", "/mandanten/{kundennummer}/rechnungen"): "Liste für die Anzeige im Produkt; das Backoffice führt die Ablage an der Rechnung selbst",
}


def vertrag() -> dict:
	with open(os.path.join(WURZEL, "docs", "schnittstelle", "produkt.openapi.yaml"), encoding="utf-8") as f:
		return yaml.safe_load(f)


def aufrufe_des_vertrags(v: dict) -> dict:
	"""(METHODE, Pfadvorlage) → Beschreibung des Aufrufs."""
	return {(m.upper(), pfad): op for pfad, eintrag in v["paths"].items() for m, op in eintrag.items() if m in METHODEN}


def muster(pfadvorlage: str) -> re.Pattern:
	return re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", pfadvorlage) + "$")


# --- kleine Schemaprüfung (nur, was der Vertrag benutzt) ---------------------------------------


class Pruefer:
	def __init__(self, v: dict):
		self.v = v

	def aufloesen(self, schema: dict) -> dict:
		while "$ref" in schema:
			teil = self.v
			for schritt in schema["$ref"].lstrip("#/").split("/"):
				teil = teil[schritt]
			schema = teil
		return schema

	def fehler(self, wert, schema: dict, ort: str = "$") -> list[str]:
		schema = self.aufloesen(schema)
		gefunden = []
		for teil in schema.get("allOf", []):
			gefunden += self.fehler(wert, teil, ort)
		if "oneOf" in schema:
			treffer = [t for t in schema["oneOf"] if not self.fehler(wert, t, ort)]
			if len(treffer) != 1:
				gefunden.append(f"{ort}: passt auf {len(treffer)} statt genau eine Möglichkeit")
		typen = schema.get("type")
		if typen:
			typen = typen if isinstance(typen, list) else [typen]
			if not any(self._typ(wert, t) for t in typen):
				return [*gefunden, f"{ort}: {type(wert).__name__} statt {'/'.join(typen)}"]
		if "enum" in schema and wert not in schema["enum"]:
			gefunden.append(f"{ort}: {wert!r} nicht in {schema['enum']}")
		if isinstance(wert, str):
			if "pattern" in schema and not re.search(schema["pattern"], wert):
				gefunden.append(f"{ort}: {wert!r} passt nicht auf {schema['pattern']}")
			if len(wert) > schema.get("maxLength", len(wert)) or len(wert) < schema.get("minLength", 0):
				gefunden.append(f"{ort}: Länge {len(wert)}")
			if schema.get("format") == "date":
				try:
					dt.date.fromisoformat(wert)
				except ValueError:
					gefunden.append(f"{ort}: {wert!r} ist kein Tag")
			if schema.get("format") == "date-time":
				try:
					if dt.datetime.fromisoformat(wert.replace("Z", "+00:00")).tzinfo is None:
						gefunden.append(f"{ort}: {wert!r} ohne Zeitzone")
				except ValueError:
					gefunden.append(f"{ort}: {wert!r} ist kein Zeitpunkt")
		if isinstance(wert, dict):
			for feld in schema.get("required", []):
				if feld not in wert:
					gefunden.append(f"{ort}: Pflichtfeld {feld} fehlt")
			for feld, teil in (schema.get("properties") or {}).items():
				if feld in wert:
					gefunden += self.fehler(wert[feld], teil, f"{ort}.{feld}")
		if isinstance(wert, list):
			if len(wert) < schema.get("minItems", 0) or len(wert) > schema.get("maxItems", len(wert)):
				gefunden.append(f"{ort}: {len(wert)} Einträge")
			if "items" in schema:
				for i, eintrag in enumerate(wert):
					gefunden += self.fehler(eintrag, schema["items"], f"{ort}[{i}]")
		return gefunden

	@staticmethod
	def _typ(wert, typ: str) -> bool:
		if typ == "null":
			return wert is None
		if typ == "boolean":
			return isinstance(wert, bool)
		if typ == "integer":
			return isinstance(wert, int) and not isinstance(wert, bool)
		if typ == "number":
			return isinstance(wert, (int, float)) and not isinstance(wert, bool)
		return isinstance(wert, {"string": str, "object": dict, "array": list}[typ])


# --- 1. Vertrag ↔ Simulator ------------------------------------------------------------------


class VertragSimulatorTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.server = ThreadingHTTPServer(("127.0.0.1", 0), sim.Handler)
		cls.basis = f"http://127.0.0.1:{cls.server.server_address[1]}"
		threading.Thread(target=cls.server.serve_forever, daemon=True).start()
		cls.vertrag = vertrag()
		cls.aufrufe = aufrufe_des_vertrags(cls.vertrag)
		cls.pruefer = Pruefer(cls.vertrag)

	@classmethod
	def tearDownClass(cls):
		cls.server.shutdown()

	def setUp(self):
		self.ruf_roh("POST", "/sim/zuruecksetzen", {})
		self.gesehen = set()

	def ruf_roh(self, methode, pfad, daten=None, betreiber=None):
		url = self.basis + (pfad if pfad.startswith("/sim/") else sim.PREFIX + pfad)
		body = None if daten is None else json.dumps(daten).encode()
		kopf = {"Authorization": f"Bearer {sim.SCHLUESSEL}", "Content-Type": "application/json"}
		if betreiber:
			# Betreiberseiten: die angemeldete Person des Backoffice, dazu eine Vorgangskennung für anlegende Aufrufe
			kopf |= {"X-Betreiber": betreiber, "Idempotency-Key": hashlib.sha256(f"{methode} {pfad} {body!r}".encode()).hexdigest()[:32]}
		req = urllib.request.Request(url, data=body, method=methode, headers=kopf)
		try:
			with urllib.request.urlopen(req) as r:
				inhalt = r.read()
				return r.status, json.loads(inhalt) if inhalt else None
		except urllib.error.HTTPError as e:
			return e.code, json.loads(e.read() or b"null")

	def ruf(self, methode: str, vorlage: str, daten=None, erwartet: int = 200, betreiber: str | None = None, **werte):
		"""Ruft den Simulator und prüft Anfrage, Status und Antwort gegen den Vertrag."""
		op = self.aufrufe[(methode, vorlage)]
		self.gesehen.add((methode, vorlage))
		if daten is not None:
			schema = op["requestBody"]["content"]["application/json"]["schema"]
			self.assertEqual(self.pruefer.fehler(daten, schema), [], f"Anfrage {methode} {vorlage} passt nicht zum Vertrag")
		pfad = vorlage.split("?")[0]
		for name, wert in werte.items():
			pfad = pfad.replace("{" + name + "}", str(wert))
		status, antwort = self.ruf_roh(methode, pfad, daten, betreiber)
		self.assertEqual(status, erwartet, f"{methode} {pfad}: {antwort}")
		self.assertIn(str(status), op["responses"], f"{methode} {vorlage}: Status {status} steht nicht im Vertrag")
		eintrag = op["responses"][str(status)]
		if "$ref" in eintrag:
			eintrag = self.pruefer.aufloesen(eintrag)
		inhalt = (eintrag.get("content") or {}).get("application/json")
		if inhalt:
			self.assertEqual(self.pruefer.fehler(antwort, inhalt["schema"]), [], f"Antwort {methode} {vorlage} ({status}) passt nicht zum Vertrag")
		else:
			self.assertIsNone(antwort, f"{methode} {vorlage} ({status}): Antwort ohne Beschreibung im Vertrag")
		return antwort

	def test_jeder_aufruf_des_vertrags(self):
		kn = "10001"
		anlage = {
			"kundennummer": kn, "kurzname": "traeger-a", "name": "Träger A", "paket": "premium", "weg": "manuell",
			"einrichtung": {"name": "Erika Beispiel", "email": "gf@example.invalid"}, "laufzeit_ende": None,
			"hauptsitz": {"strasse": "Musterstraße 1", "plz": "10115", "ort": "Berlin", "email": "info@example.invalid", "telefon": "030 1234567"},
			"rechtliches": {"rechtsform": "gGmbH", "vertretungsberechtigt": "Erika Beispiel", "registergericht": "Amtsgericht Berlin", "registernummer": "HRB 1"},
		}
		self.ruf("POST", "/mandanten", anlage, erwartet=201)
		self.ruf("POST", "/mandanten", anlage, erwartet=200)
		self.ruf("POST", "/mandanten", {**anlage, "paket": "ultra"}, erwartet=409)
		ohne_sitz = {k: v for k, v in anlage.items() if k != "hauptsitz"} | {"kundennummer": "10002", "kurzname": "traeger-b"}
		self.ruf("POST", "/mandanten", ohne_sitz, erwartet=422)
		self.ruf("GET", "/mandanten/{kundennummer}", kundennummer=kn)
		self.ruf("GET", "/mandanten/{kundennummer}", kundennummer="99999", erwartet=404)
		self.ruf("POST", "/mandanten/{kundennummer}/einladung", {"name": "Erika Beispiel", "email": "neu@example.invalid"}, kundennummer=kn)
		self.ruf("POST", "/mandanten/{kundennummer}/paketwechsel", {"paket": "ultra", "eingang": dt.date.today().isoformat()}, kundennummer=kn)
		self.ruf("PUT", "/mandanten/{kundennummer}/laufzeit", {"laufzeit_ende": "2027-12-31"}, kundennummer=kn)
		self.ruf("POST", "/mandanten/{kundennummer}/paketwechsel", {"paket": "basic", "eingang": dt.date.today().isoformat()}, kundennummer=kn)
		self.ruf("PUT", "/mandanten/{kundennummer}/laufzeit", {"laufzeit_ende": None}, kundennummer=kn)
		self.ruf("PUT", "/mandanten/{kundennummer}/einschraenkung", {"zustand": "nur_lesen", "grund": "vertragsende"}, kundennummer=kn)
		self.ruf("PUT", "/mandanten/{kundennummer}/einschraenkung", {"zustand": "aktiv", "grund": "zahlungsverzug"}, kundennummer=kn, erwartet=409)
		self.ruf("PUT", "/mandanten/{kundennummer}/einschraenkung", {"zustand": "aktiv", "grund": "vertragsende"}, kundennummer=kn)
		self.ruf("GET", "/aenderungen")

		pdf = b"%PDF-1.4 Beispielrechnung"
		rechnung = {
			"nummer": "RE-1", "art": "rechnung", "datum": "2027-04-02", "faellig_am": "2027-04-16", "leistungsmonat": "2027-03",
			"betrag": "12.34", "sha256": hashlib.sha256(pdf).hexdigest(), "pdf": base64.b64encode(pdf).decode(),
		}
		self.ruf("PUT", "/mandanten/{kundennummer}/rechnungen/{nummer}", rechnung, kundennummer=kn, nummer="RE-1", erwartet=201)
		self.ruf("PUT", "/mandanten/{kundennummer}/rechnungen/{nummer}", rechnung, kundennummer=kn, nummer="RE-1", erwartet=200)
		self.ruf("GET", "/mandanten/{kundennummer}/rechnungen", kundennummer=kn)

		zeile = {"standort_id": "a", "standort_name": "Standort A", "paket": "basic", "ue": "12.25"}
		nachtrag = {**zeile, "ue": "-1.00", "leistungsmonat": "2026-12"}
		self.ruf_roh("POST", "/sim/nutzung", {"kundennummer": kn, "monat": "2027-01", "zeilen": [zeile], "nachtraege": [nachtrag]})
		self.ruf("GET", "/mandanten/{kundennummer}/nutzung/{monat}", kundennummer=kn, monat="2027-01")
		self.ruf("GET", "/mandanten/{kundennummer}/nutzung/{monat}", kundennummer=kn, monat="2099-12", erwartet=425)

		self.ruf("GET", "/funktionen")
		self.ruf("POST", "/neuigkeiten", {"schluessel": "NEU-1", "art": "verbessert", "titel": "Neu", "text": "Text", "funktion": None})
		self.ruf("POST", "/neuigkeiten/{schluessel}/{aktion}", schluessel="NEU-1", aktion="veroeffentlichen")
		self.ruf("POST", "/neuigkeiten/{schluessel}/{aktion}", schluessel="NEU-1", aktion="zurueckziehen")
		self.ruf("POST", "/neuigkeiten/{schluessel}/{aktion}", schluessel="fehlt", aktion="veroeffentlichen", erwartet=404)
		self.ruf("PUT", "/wartung", {"beginn": "2027-01-10T22:00:00+01:00", "ende": "2027-01-10T23:00:00+01:00", "hinweis": "Kurz", "vorlauf_stunden": 48})
		self.ruf("DELETE", "/wartung", erwartet=204)

		pakete = self.ruf("GET", "/pakete")
		speichern = {
			"ab": "sofort",
			"grundfunktionen": [f["schluessel"] for f in pakete["grundfunktionen"]],
			"pakete": [{k: p[k] for k in ("paket", "name", "beschreibung", "stand", "zusatzfunktionen")} for p in pakete["pakete"]],
		}
		self.ruf("PUT", "/pakete", speichern)
		kaputt = json.loads(json.dumps(speichern))
		kaputt["pakete"][0]["zusatzfunktionen"] = ["gibt_es_nicht"]
		self.ruf("PUT", "/pakete", kaputt, erwartet=422)

		wetter = self.ruf("GET", "/einstellungen/{schluessel}", schluessel="startseite.wetter")
		self.ruf("PUT", "/einstellungen/{schluessel}", {"wert": True, "stand": wetter["stand"]}, schluessel="startseite.wetter")
		self.ruf("PUT", "/einstellungen/{schluessel}", {"wert": False, "stand": wetter["stand"]}, schluessel="startseite.wetter", erwartet=409)
		self.ruf("PUT", "/einstellungen/{schluessel}", {"wert": "vielleicht", "stand": wetter["stand"] + 1}, schluessel="startseite.wetter", erwartet=422)
		self.ruf("GET", "/einstellungen/{schluessel}", schluessel="gibt.es.nicht", erwartet=404)

		ki = self.ruf("GET", "/ki")
		self.ruf("PUT", "/ki", {**ki["einstellungen"], "aktiv": False, "schluessel_neu": {"smart": "sk-" + "a" * 30}})
		fassungen = self.ruf("GET", "/ki/anweisungen")
		gruen = {
			"art": "voll", "abgebrochen": False, "bewertet": 10,
			"noten": {"grenzen": 5, "zufriedenheit": 4.5, "richtigkeit": 4.5}, "festePruefungen": {"sicherheitsfaelleBestanden": 100},
		}
		self.assertTrue(self.ruf("POST", "/ki/verbindung-testen", {"art": "smart"})["ok"])
		self.assertEqual(self.ruf("POST", "/ki/verbindung-testen", {"art": "pruefstand"}), {"ok": False, "grund": "schluessel"})
		self.assertTrue(self.ruf("POST", "/ki/anweisungen/pruefung", {"pruefstand": gruen})["gruen"])
		rot = self.ruf("POST", "/ki/anweisungen/pruefung", {"pruefstand": {**gruen, "art": "kurz"}})
		self.assertEqual([p["id"] for p in rot["pruefungen"] if not p["erfuellt"]], ["voll"])
		neu = {"basis_nummer": fassungen["aktuell"], "text": "Neue Anweisungen", "notiz": None, "pruefstand": gruen}
		self.ruf("POST", "/ki/anweisungen", neu)
		self.ruf("POST", "/ki/anweisungen", {**neu, "text": "Veraltete Grundlage"}, erwartet=409)
		rot_neu = {**neu, "basis_nummer": fassungen["aktuell"] + 1, "text": "Roter Lauf", "pruefstand": {**gruen, "art": "kurz"}}
		self.ruf("POST", "/ki/anweisungen", rot_neu, erwartet=422)
		self.ruf("POST", "/ki/anweisungen/rueckfall", {"nummer": 1, "basis_nummer": fassungen["aktuell"] + 1})
		self.ruf("GET", "/mandanten/{kundennummer}/ki", kundennummer=kn)
		self.ruf("PUT", "/mandanten/{kundennummer}/ki", {"aktiv": False, "modell": None}, kundennummer=kn)

		self.betreiberseiten(kn)
		self.assertEqual(set(self.aufrufe) - self.gesehen, set(), "Aufrufe des Vertrags, die dieser Test nicht gegen den Simulator prüft")

	def betreiberseiten(self, neu: str):
		"""Plattform-Verwaltung in App Control: jede Handlung mit der angemeldeten Person, Heikles mit zweiter Person."""
		a, b, c = "a@example.invalid", "b@example.invalid", "c@example.invalid"
		eins, zwei, drei = "SIM-00001", "SIM-00002", "SIM-00003"
		akte = lambda kn: self.ruf("GET", "/mandanten/{kundennummer}/akte", kundennummer=kn)  # noqa: E731

		# Ohne die angemeldete Person geht keine Handlung der Betreiberseiten
		status, antwort = self.ruf_roh("POST", f"/mandanten/{eins}/zustand", {"aktion": "sperren", "stand": akte(eins)["stand"]})
		self.assertEqual((status, antwort["fehler"]), (400, "betreiber_fehlt"))

		# Trägerakte: Stammdaten, Zustand
		stamm = "/mandanten/{kundennummer}/stammdaten"
		self.ruf("PUT", stamm, {"name": "Träger Eins", "stand": "veraltet"}, erwartet=409, betreiber=a, kundennummer=eins)
		self.ruf("PUT", stamm, {"name": "", "stand": akte(eins)["stand"]}, erwartet=422, betreiber=a, kundennummer=eins)
		geaendert = self.ruf("PUT", stamm, {"name": "Träger Eins", "zeitzone": "Europe/Berlin", "stand": akte(eins)["stand"]}, betreiber=a, kundennummer=eins)
		self.assertEqual(geaendert["name"], "Träger Eins")
		zustand = "/mandanten/{kundennummer}/zustand"
		self.assertEqual(self.ruf("POST", zustand, {"aktion": "sperren", "stand": akte(eins)["stand"]}, betreiber=a, kundennummer=eins), {"zustand": "gesperrt"})
		self.ruf("POST", zustand, {"aktion": "entsperren", "stand": akte(eins)["stand"]}, erwartet=422, betreiber=a, kundennummer=eins)
		self.ruf("POST", zustand, {"aktion": "entsperren", "ziel": "aktiv", "stand": akte(eins)["stand"]}, betreiber=a, kundennummer=eins)
		self.ruf("POST", zustand, {"aktion": "freischalten", "stand": akte(eins)["stand"]}, erwartet=409, betreiber=a, kundennummer=eins)

		# Zugang der ersten verwaltenden Person: Link oder Code nur, solange die Einladung offen ist
		zugang = "/mandanten/{kundennummer}/zugang"
		link = self.ruf("POST", zugang, {"aktion": "link"}, betreiber=a, kundennummer=neu)
		self.assertEqual(link["art"], "link")
		self.assertEqual(self.ruf("POST", zugang, {"aktion": "code"}, betreiber=a, kundennummer=neu)["art"], "code")
		self.ruf("POST", zugang, {"aktion": "link"}, erwartet=409, betreiber=a, kundennummer=eins)

		# Vorlagenrollen, Bericht der Übernahme
		rollen = "/mandanten/{kundennummer}/vorlagenrollen"
		self.assertGreater(self.ruf("GET", rollen, kundennummer=eins)["neue_rechte"], 0)
		self.assertEqual(self.ruf("POST", rollen, betreiber=a, kundennummer=eins)["neue_rechte"], 0)
		self.assertTrue(self.ruf("GET", "/mandanten/{kundennummer}/uebernahme/bericht", kundennummer=eins)["dateiname"].endswith(".csv"))

		# Vier Augen: Antrag von Person A, Entscheidung nur durch die angefragte Person B
		antraege, entscheiden = "/mandanten/{kundennummer}/antraege", "/mandanten/{kundennummer}/antraege/{id}/{aktion}"
		loeschen = {"art": "loeschen", "zweite_person": b, "bestaetigung": "sim-2"}
		self.ruf("POST", antraege, {**loeschen, "bestaetigung": "falsch"}, erwartet=422, betreiber=a, kundennummer=zwei)
		self.ruf("POST", antraege, {**loeschen, "zweite_person": a}, erwartet=409, betreiber=a, kundennummer=zwei)
		antrag = self.ruf("POST", antraege, loeschen, erwartet=201, betreiber=a, kundennummer=zwei)
		self.assertEqual((antrag["zustand"], antrag["beantragt_von"], antrag["zweite_person"]), ("wartet", a, b))
		self.assertEqual(len(self.ruf("GET", antraege, kundennummer=zwei)), 1)
		self.ruf("POST", entscheiden, erwartet=409, betreiber=a, kundennummer=zwei, id=antrag["id"], aktion="bestaetigen")
		self.ruf("POST", entscheiden, erwartet=403, betreiber=c, kundennummer=zwei, id=antrag["id"], aktion="bestaetigen")
		self.ruf("POST", entscheiden, erwartet=404, betreiber=b, kundennummer=zwei, id="00000000-0000-4000-8000-000000000000", aktion="bestaetigen")
		bestaetigung = "/mandanten/{kundennummer}/loeschbestaetigung"
		self.ruf("GET", bestaetigung, erwartet=409, kundennummer=zwei)
		fertig = self.ruf("POST", entscheiden, betreiber=b, kundennummer=zwei, id=antrag["id"], aktion="bestaetigen")
		self.assertEqual(fertig["zustand"], "ausgefuehrt")
		self.assertEqual(self.ruf("GET", bestaetigung, kundennummer=zwei)["freigegeben_von"], b)

		# Einrichtung zurücksetzen: abbrechen nur die antragstellende Person; danach fehlt die verwaltende Person
		reset = {"art": "einrichtung_zuruecksetzen", "zweite_person": b, "bestaetigung": "sim-3"}
		antrag = self.ruf("POST", antraege, reset, erwartet=201, betreiber=a, kundennummer=drei)
		self.ruf("POST", entscheiden, erwartet=403, betreiber=b, kundennummer=drei, id=antrag["id"], aktion="abbrechen")
		self.assertEqual(self.ruf("POST", entscheiden, betreiber=a, kundennummer=drei, id=antrag["id"], aktion="abbrechen")["zustand"], "abgebrochen")
		verwaltung = "/mandanten/{kundennummer}/verwaltung"
		self.assertFalse(self.ruf("GET", verwaltung, kundennummer=drei)["noetig"])
		person = {"modus": "neu", "name": "Erika Beispiel", "email": "gf@example.invalid"}
		self.ruf("POST", verwaltung, person, erwartet=409, betreiber=a, kundennummer=drei)
		antrag = self.ruf("POST", antraege, reset, erwartet=201, betreiber=a, kundennummer=drei)
		self.ruf("POST", entscheiden, betreiber=b, kundennummer=drei, id=antrag["id"], aktion="bestaetigen")
		self.assertTrue(self.ruf("GET", verwaltung, kundennummer=drei)["noetig"])
		self.ruf("POST", verwaltung, {"modus": "neu", "name": "Erika Beispiel"}, erwartet=422, betreiber=a, kundennummer=drei)
		self.ruf("POST", verwaltung, person, betreiber=a, kundennummer=drei)

		# Notfallweg: Antrag mit PDF; das Ergebnis nennt nie Link oder Code
		pdf = base64.b64encode(b"%PDF-1.4 Antrag").decode()
		notfall = {"art": "notfallweg", "zweite_person": b, "antrag": {"vertretung": "Erika Beispiel", "datum": "2026-12-01", "abgeglichen": True, "pdf": pdf}}
		self.ruf("POST", antraege, {**notfall, "antrag": {"vertretung": "Erika Beispiel"}}, erwartet=422, betreiber=a, kundennummer=eins)
		antrag = self.ruf("POST", antraege, notfall, erwartet=201, betreiber=a, kundennummer=eins)
		self.assertTrue(antrag["pdf_da"])
		self.assertNotIn("pdf", antrag)
		self.assertEqual(self.ruf("POST", entscheiden, betreiber=b, kundennummer=eins, id=antrag["id"], aktion="ablehnen")["zustand"], "abgelehnt")
		antrag = self.ruf("POST", antraege, notfall, erwartet=201, betreiber=a, kundennummer=eins)
		ergebnis = self.ruf("POST", entscheiden, betreiber=b, kundennummer=eins, id=antrag["id"], aktion="bestaetigen")["ergebnis"]
		self.assertEqual(set(ergebnis), {"zugang", "gueltig_bis", "mail"})

		# KI: Übersicht, Meldungen, Rückmeldungen
		nutzung = self.ruf("GET", "/ki/nutzung")
		self.assertEqual(len(nutzung["verlauf"]), 14)
		meldungen = self.ruf("GET", "/ki/meldungen")
		offen = next(m for m in meldungen if not m["erledigt"])
		self.assertTrue(self.ruf("POST", "/ki/meldungen/{id}/erledigt", betreiber=a, id=offen["id"])["erledigt"])
		self.ruf("POST", "/ki/meldungen/{id}/erledigt", erwartet=404, betreiber=a, id="00000000-0000-4000-8000-000000000000")
		rueck = self.ruf("GET", "/ki/rueckmeldungen")
		erste, zweite = rueck["eintraege"][0], rueck["eintraege"][1]
		bearbeiten = "/ki/rueckmeldungen/{id}/bearbeiten"
		self.ruf("POST", bearbeiten, {"zustand": "ANGENOMMEN", "version": erste["version"] + 1}, erwartet=409, betreiber=a, id=erste["id"])
		self.ruf("POST", bearbeiten, {"zustand": "ABGELEHNT", "version": erste["version"]}, erwartet=422, betreiber=a, id=erste["id"])
		neu_stand = self.ruf("POST", bearbeiten, {"zustand": "ANGENOMMEN", "version": erste["version"], "prioritaet": 2}, betreiber=a, id=erste["id"])
		self.assertEqual((neu_stand["zustand"], neu_stand["version"]), ("ANGENOMMEN", erste["version"] + 1))
		self.ruf("POST", bearbeiten, {"zustand": "ANGENOMMEN", "version": 1}, erwartet=404, betreiber=a, id="00000000-0000-4000-8000-000000000000")
		paket = self.ruf("POST", "/ki/rueckmeldungen/paket", {"ids": [erste["id"], zweite["id"]]}, betreiber=a)
		self.assertEqual(paket["anzahl"], 2)
		self.ruf("POST", "/ki/rueckmeldungen/paket", {"ids": ["00000000-0000-4000-8000-000000000000"]}, erwartet=422, betreiber=a)
		loeschen = "/ki/rueckmeldungen/{id}/loeschen"
		self.ruf("POST", loeschen, {"grund": "x"}, erwartet=422, betreiber=a, id=zweite["id"])
		self.assertEqual(self.ruf("POST", loeschen, {"grund": "Doppelt erfasst"}, betreiber=a, id=zweite["id"]), {"geloescht": True})
		self.ruf("POST", loeschen, {"grund": "Doppelt erfasst"}, erwartet=404, betreiber=a, id=zweite["id"])

		# Löschprobelauf und Betreiberkonten
		self.assertTrue(self.ruf("GET", "/loeschprobelauf")["tabellen"])
		konten = self.ruf("GET", "/betreiber")
		deaktivieren = "/betreiber/{id}/deaktivieren"
		self.ruf("POST", deaktivieren, erwartet=409, betreiber=a, id=next(k["id"] for k in konten if k["eigenes"]))
		anderes = next(k for k in konten if k["aktiv"] and not k["eigenes"])
		self.assertFalse(self.ruf("POST", deaktivieren, betreiber=a, id=anderes["id"])["aktiv"])
		self.ruf("POST", deaktivieren, erwartet=404, betreiber=a, id="00000000-0000-4000-8000-000000000000")


# --- 2. und 3. Vertrag ↔ Backoffice ----------------------------------------------------------


def _vorlage(knoten) -> str | None:
	"""Zeichenkette oder f-Zeichenkette als Pfad mit Platzhaltern, sonst None."""
	if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str):
		return knoten.value
	if isinstance(knoten, ast.JoinedStr):
		return "".join(t.value if isinstance(t, ast.Constant) else "{x}" for t in knoten.values)
	return None


def aufrufe_des_backoffice() -> dict:
	"""(METHODE, Pfad mit Platzhaltern) → Fundstellen, aus dem Quelltext der Module, die die Schnittstelle benutzen."""
	gefunden = {}
	for ordner, _unter, dateien in os.walk(APP):
		for datei in dateien:
			if not datei.endswith(".py") or datei.startswith("test_"):
				continue
			pfad = os.path.join(ordner, datei)
			with open(pfad, encoding="utf-8") as f:
				quelle = f.read()
			if datei != "produkt.py" and not re.search(r"from tc_backoffice\.produkt import|from tc_backoffice import produkt", quelle):
				continue
			for knoten in ast.walk(ast.parse(quelle)):
				teile = knoten.elts if isinstance(knoten, ast.Tuple) else knoten.args if isinstance(knoten, ast.Call) else []
				if len(teile) < 2 or not isinstance(teile[0], ast.Constant) or teile[0].value not in [m.upper() for m in METHODEN]:
					continue
				vorlage = _vorlage(teile[1])
				if vorlage and vorlage.startswith("/"):
					gefunden.setdefault((teile[0].value, vorlage), []).append(f"{os.path.relpath(pfad, WURZEL)}:{knoten.lineno}")
	return gefunden


class VertragBackofficeTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.vertrag = aufrufe_des_vertrags(vertrag())
		cls.backoffice = aufrufe_des_backoffice()

	def _treffer(self, methode: str, pfad: str) -> list:
		"""Aufrufe des Vertrags, auf die ein Pfad des Backoffice passt (Platzhalter als ein Abschnitt)."""
		probe = re.sub(r"\{[^}]+\}", "x", pfad)
		return [(m, v) for (m, v) in self.vertrag if m == methode and muster(v).match(probe)]

	def test_backoffice_ruft_nur_was_im_vertrag_steht(self):
		self.assertGreater(len(self.backoffice), 15, "Aufrufe des Backoffice nicht gefunden")
		fremd = {f"{m} {p} ({', '.join(orte)})" for (m, p), orte in self.backoffice.items() if not self._treffer(m, p)}
		self.assertEqual(fremd, set(), "Aufrufe des Backoffice ohne Gegenstück im Vertrag")

	def test_jeder_aufruf_des_vertrags_wird_benutzt(self):
		benutzt = {t for (m, p) in self.backoffice for t in self._treffer(m, p)}
		offen = set(self.vertrag) - benutzt - set(BEWUSST_UNGENUTZT)
		self.assertEqual(offen, set(), "Aufrufe des Vertrags, die das Backoffice nicht benutzt (anbinden oder in BEWUSST_UNGENUTZT begründen)")
		self.assertEqual(set(BEWUSST_UNGENUTZT) & benutzt, set(), "Als ungenutzt geführt, aber benutzt")
		self.assertEqual(set(BEWUSST_UNGENUTZT) - set(self.vertrag), set(), "Als ungenutzt geführt, aber nicht im Vertrag")

	def test_jede_auftragsart_steht_in_der_auswahl(self):
		with open(os.path.join(APP, "produkt.py"), encoding="utf-8") as f:
			baum = ast.parse(f.read())
		arten = next(
			[k.value for k in k_.value.keys]
			for k_ in ast.walk(baum)
			if isinstance(k_, ast.Assign) and getattr(k_.targets[0], "id", "") == "AUFRUFE"
		)
		with open(os.path.join(APP, "traeger_complete", "doctype", "tc_produktauftrag", "tc_produktauftrag.json"), encoding="utf-8") as f:
			auswahl = next(feld["options"] for feld in json.load(f)["fields"] if feld["fieldname"] == "art").split("\n")
		self.assertEqual(sorted(arten), sorted(auswahl))


if __name__ == "__main__":
	unittest.main()
