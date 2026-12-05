#!/usr/bin/env python3
"""Simulator des Produkts nach docs/schnittstelle/produkt.openapi.yaml (SV-1).

Nur für die lokale Umgebung und Tests. Daten liegen im Speicher und sind erfunden.
Umgebung:
  SIM_SCHLUESSEL   erwarteter Schlüssel des Dienstkontos (Standard: sim-schluessel)
  SIM_MANDANTEN    Zahl vorab angelegter Beispielträger (Standard: 3)
  SIM_PORT         Port (Standard: 8099)
Steuerung für Tests (ohne Schlüssel nicht erreichbar):
  POST /sim/zuruecksetzen {"anzahl": n, "nummer_ab": k}  Zustand leeren, n Beispielträger neu anlegen
                                     (Standard SIM_MANDANTEN; mit nummer_ab Kundennummern k, k+1, …)
  POST /sim/stoerung {"anzahl": n}   die nächsten n Aufrufe mit 503 beantworten
  POST /sim/nutzung                  Nutzung eines Monats fest vorgeben
  POST /sim/einrichtung              Einrichtungsstand eines Mandanten setzen
  POST /sim/ki_schluessel {"gesetzt": b}  Schlüssel für Smart in der Plattform hinterlegt oder nicht
  GET  /sim/ki_schluessel            hinterlegte Schlüssel (nur für Tests der Übertragung)
"""

import calendar
import datetime as dt
import base64
import hashlib
import json
import os
import re
import threading
import uuid
from decimal import Decimal
from zoneinfo import ZoneInfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import betreiber_sim  # noqa: E402  KI-Seiten (Übersicht, Meldungen, Rückmeldungen)

PREFIX = "/api/betreiber/v1"
PAKETE = ["basic", "premium", "ultra"]
GRUENDE = {"zahlungsverzug", "vertragsende"}
SCHLUESSEL = os.environ.get("SIM_SCHLUESSEL", "sim-schluessel")
MAX_PDF = 5 * 1024 * 1024
NUR_LESEN_JE_STUNDE = int(os.environ.get("SIM_NUR_LESEN_JE_STUNDE", "20"))
KUNDENNUMMER = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Kurzname wie im Produkt (tenants.ts): beginnt mit Buchstabe oder Ziffer; hier mindestens drei Zeichen
KURZNAME = re.compile(r"^[a-z0-9][a-z0-9-]{2,39}$")
NEUIGKEIT_ARTEN = ("neu", "verbessert", "behoben")
EMAIL_IM_TEXT = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
# Telefonnummer wie im Produkt: sechs oder mehr Ziffern, auch mit Leerzeichen, Schrägstrich oder Bindestrich dazwischen
TELEFON = re.compile(r"\d(?:[ /-]?\d){5,}")
# Anschrift und Rechtliches bei der Anlage, Regeln wie im Produkt (master_data/profile.ts)
HAUPTSITZ_FELDER = {"strasse": 200, "plz": 5, "ort": 200, "email": 254, "telefon": 50}
RECHTLICHES_FELDER = {"rechtsform": 100, "vertretungsberechtigt": 1000, "registergericht": 100, "registernummer": 50}
STRASSE = re.compile(r"[^\W\d_].*\d")
PLZ = re.compile(r"^[0-9]{5}$")
RUFNUMMER = re.compile(r"^\+?[0-9][0-9 ()/-]{5,}$")
REGISTERGERICHT = re.compile(r"^Amtsgericht \S")
# Wie src/lib/mail-sperrliste.ts
DOMAIN = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")
# Pakete und KI (Pflege aus dem Backoffice): Funktionskatalog wie im Produkt, Namen erfunden
# Funktionskatalog und erste Belegung der Pakete wie im Produkt (Kopie: tc_backoffice/produkt_katalog.json, Test prüft Gleichheit)
KATALOG = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "katalog.json"), encoding="utf-8"))
GRUNDFUNKTIONEN = {f["schluessel"]: f["name"] for f in KATALOG["grundfunktionen"]}
ZUSATZFUNKTIONEN = {f["schluessel"]: f["gruppe"] for f in KATALOG["zusatzfunktionen"]}
FUNKTIONSNAMEN = {**GRUNDFUNKTIONEN, **{f["schluessel"]: f["name"] for f in KATALOG["zusatzfunktionen"]}}
# Bereich jeder Funktion, falls sie Zusatzfunktion ist (Grundfunktionen des Katalogs: keiner, also „Weitere Funktionen“)
HEIMAT = {f: ZUSATZFUNKTIONEN.get(f) for f in FUNKTIONSNAMEN}
MODELLE = {"claude-haiku-5-5": "Claude Haiku 5.5", "claude-sonnet-5-5": "Claude Sonnet 5.5", "claude-opus-5-5": "Claude Opus 5.5"}
# Ausgabepreis in US-Dollar je Million Token wie im Produkt (src/lib/smart/preise.ts); Grundlage der Warnung beim Modellwechsel
AUSGABEPREIS = {"claude-haiku-5-5": 0.5, "claude-sonnet-5-5": 10, "claude-opus-5-5": 20}
EU_REGIONEN = {"eu-central-1", "eu-central-2", "eu-west-1", "eu-west-3", "eu-north-1", "eu-south-1", "eu-south-2"}
# Grundfassung der Anweisungen wörtlich wie im Produkt (src/lib/smart/schleife/anweisungen-v1.ts, ANWEISUNGEN_V1)
ANWEISUNG_1 = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "anweisung_v1.txt"), encoding="utf-8").read()

lock = threading.Lock()
zustand: dict = {}


def vorlauf_gueltig(wert) -> bool:
	"""Vorlauf der Ankündigung (platform.maintenance_lead_hours): ganze Stunden von 1 bis 168."""
	return isinstance(wert, int) and not isinstance(wert, bool) and 1 <= wert <= 168


def jetzt() -> dt.datetime:
	return dt.datetime.now(dt.UTC).replace(microsecond=0)


def heute() -> dt.date:
	# Datum der Plattform in Ortszeit: die Site rechnet in Europe/Berlin, der Container in UTC.
	return dt.datetime.now(ZoneInfo("Europe/Berlin")).date()


def iso(t: dt.datetime) -> str:
	return t.isoformat().replace("+00:00", "Z")


def plus_monat(d: dt.date) -> dt.date:
	jahr, monat = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
	return dt.date(jahr, monat, min(d.day, calendar.monthrange(jahr, monat)[1]))


def downgrade_ab(eingang: dt.date) -> dt.date:
	"""Mindestens ein Monat, wirksam zum 15. oder Monatsende; das kleinere Paket gilt ab dem 16. bzw. 1."""
	frist = plus_monat(eingang)
	if frist.day <= 15:
		return frist.replace(day=16)
	return plus_monat(frist.replace(day=1))


def zahl(seed: str, unten: int, oben: int) -> int:
	h = int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16)
	return unten + h % (oben - unten + 1)


def neuer_mandant(daten: dict, test: bool = False) -> dict:
	kn = daten["kundennummer"]
	n_standorte = zahl(kn + "s", 1, 3)
	m = {
		"kundennummer": kn,
		"mandant_id": str(uuid.uuid5(uuid.NAMESPACE_URL, "tc-sim/" + kn)),
		"kurzname": daten["kurzname"],
		"name": daten["name"],
		"zustand": "test" if test else "aktiv",
		"grund": None,
		"einrichtung": {"stand": "eingeladen", "schritt": None, "einladung": "offen", "erste_ue_am": None},
		"paket": {"aktuell": daten["paket"], "seit": heute().isoformat(), "naechstes": None},
		"laufzeit_ende": daten.get("laufzeit_ende"),
		"zahlen": {"mitarbeitende": zahl(kn + "m", 1, 40), "teilnehmende": zahl(kn + "t", 0, 400), "standorte": n_standorte},
		"standorte": [{"id": f"{kn}-st{i + 1}", "name": f"Standort {i + 1}", "aktiv": True} for i in range(n_standorte)],
		"geaendert_am": iso(jetzt()),
		"_anlage": anlage_daten(daten),
	}
	return m


def anlage_daten(d: dict) -> dict:
	"""Was bei der Anlage zählt: Derselbe Aufruf mit denselben Daten ist eine Wiederholung, sonst 409."""
	return {k: d.get(k) for k in ("kurzname", "name", "paket", "weg")} | {
		"email": d["einrichtung"]["email"], "hauptsitz": d.get("hauptsitz") or None, "rechtliches": d.get("rechtliches") or None,
	}


def anschrift_fehler(d: dict) -> str | None:
	"""Hauptsitz und Rechtliches wie im Produkt prüfen; gibt den Grund der Ablehnung zurück."""
	sitz, recht = d.get("hauptsitz"), d.get("rechtliches")
	if recht and not sitz:
		return "Rechtliche Angaben nur zusammen mit dem Hauptsitz"
	for block, felder in ((sitz, HAUPTSITZ_FELDER), (recht, RECHTLICHES_FELDER)):
		if block is None:
			continue
		if not isinstance(block, dict) or set(block) - set(felder):
			return "Unbekanntes Feld in Hauptsitz oder Rechtliches"
		for feld, laenge in felder.items():
			if feld in block and (not isinstance(block[feld], str) or not block[feld].strip() or len(block[feld]) > laenge):
				return f"{feld} leer oder zu lang"
	if sitz is not None:
		if any(not sitz.get(f) for f in ("strasse", "plz", "ort")):
			return "Straße, PLZ und Ort sind Pflicht"
		if not STRASSE.search(sitz["strasse"]) or not PLZ.match(sitz["plz"]):
			return "Straße ohne Hausnummer oder PLZ nicht fünfstellig"
		if "email" in sitz and not EMAIL.match(sitz["email"]):
			return "E-Mail-Adresse des Trägers ungültig"
		if "telefon" in sitz and not RUFNUMMER.match(sitz["telefon"]):
			return "Telefon ungültig"
	if recht and "registergericht" in recht and not REGISTERGERICHT.match(recht["registergericht"]):
		return "Registergericht in der Form „Amtsgericht Ort“"
	return None


def zuruecksetzen(anzahl: int | None = None, nummer_ab: int | None = None) -> None:
	zustand.clear()
	zustand.update({"mandanten": {}, "nutzung": {}, "neuigkeiten": {}, "wartung": None, "stoerung": 0, "nur_lesen": [], "rechnungen": {}})
	zustand.update(
		{
			"pakete": {
				p["paket"]: {"name": p["name"], "beschreibung": p["beschreibung"], "stand": 1, "zusatzfunktionen": sorted(p["zusatzfunktionen"]), "geplant": None}
				for p in KATALOG["pakete"]
			},
			"grund": {"liste": list(GRUNDFUNKTIONEN), "geplant": None},
			"ki": None,
			"ki_schluessel": {"smart": None, "pruefstand": None},
			"anweisungen": [],
			"ki_traeger": {},
			# Plattform-Einstellungen, die das Backoffice pflegt (plans.ts PLATFORM_SETTING_CATALOG)
			"einstellungen": {
				"plans.change_on": {"wert": "any_day", "stand": 0, "geaendert_am": None},
				"mail.blocked_domains": {"wert": ["azav-pilot.de"], "stand": 0, "geaendert_am": None},
				"startseite.wetter": {"wert": False, "stand": 0, "geaendert_am": None},
				"platform.maintenance_lead_hours": {"wert": 24, "stand": 0, "geaendert_am": None},
			},
		}
	)
	for i in range(anzahl if anzahl is not None else int(os.environ.get("SIM_MANDANTEN", "3"))):
		# Mit nummer_ab Kundennummern wie Debitorennummern (Bestandsträger, BO-23)
		kn = str(nummer_ab + i) if nummer_ab else f"SIM-{i + 1:05d}"
		m = neuer_mandant(
			{
				"kundennummer": kn, "kurzname": f"sim-{i + 1}", "name": f"Beispielträger {i + 1}",
				"paket": PAKETE[i % 3], "weg": "manuell", "einrichtung": {"name": "Beispiel", "email": f"gf{i + 1}@example.invalid"},
			}
		)
		m["einrichtung"] = {"stand": "abgeschlossen", "schritt": None, "einladung": "angenommen", "erste_ue_am": "2026-11-02"}
		zustand["mandanten"][kn] = m
	betreiber_sim.vorbelegen(zustand, jetzt())


def oeffentlich(m: dict) -> dict:
	return {k: v for k, v in m.items() if not k.startswith("_")}


def geaendert(m: dict) -> None:
	m["geaendert_am"] = iso(jetzt())


def aktuelles_paket(m: dict) -> None:
	n = m["paket"]["naechstes"]
	if n and dt.date.fromisoformat(n["ab"]) <= heute():
		m["paket"] = {"aktuell": n["paket"], "seit": n["ab"], "naechstes": None}
		geaendert(m)


def ue(wert) -> str:
	return f"{Decimal(str(wert)).quantize(Decimal('0.01'))}"


def nutzung(m: dict, monat: str) -> dict:
	vorgabe = zustand["nutzung"].get((m["kundennummer"], monat))
	if vorgabe is not None:
		return {"kundennummer": m["kundennummer"], "monat": monat, **vorgabe}
	zeilen = []
	for st in m["standorte"]:
		minuten = zahl(f"{m['kundennummer']}{st['id']}{monat}", 0, 400000)
		zeilen.append({"standort_id": st["id"], "standort_name": st["name"], "paket": m["paket"]["aktuell"], "ue": ue(Decimal(minuten) / 45 / 10)})
	return {"kundennummer": m["kundennummer"], "monat": monat, "zeilen": zeilen, "nachtraege": []}


def ziel_funktionen(paket: str) -> list:
	"""Zusatzfunktionen, die nach dem letzten Speichern gelten werden (geplant vor geltend)."""
	p = zustand["pakete"][paket]
	return (p["geplant"] or p)["zusatzfunktionen"]


def ziel_grund() -> list:
	g = zustand["grund"]
	return (g["geplant"] or g)["liste"]


def pakete_uebersicht() -> dict:
	for p in [*zustand["pakete"].values(), zustand["grund"]]:
		if p["geplant"] and dt.date.fromisoformat(p["geplant"]["ab"]) <= heute():
			schluessel = "liste" if "liste" in p else "zusatzfunktionen"
			p[schluessel], p["geplant"] = p["geplant"][schluessel], None
	zahl_je_paket = {k: sum(1 for m in zustand["mandanten"].values() if m["paket"]["aktuell"] == k) for k in PAKETE}
	grund = zustand["grund"]["liste"]
	return {
		"altbestand": zustand.get("altbestand", 0),
		"grundfunktionen": [{"schluessel": f, "name": FUNKTIONSNAMEN[f], "gruppe": HEIMAT[f]} for f in grund],
		"zusatzfunktionen": [{"schluessel": f, "name": FUNKTIONSNAMEN[f], "gruppe": HEIMAT[f]} for f in FUNKTIONSNAMEN if f not in grund],
		"grundfunktionen_geplant": zustand["grund"]["geplant"],
		"pakete": [{"paket": k, **{f: v for f, v in zustand["pakete"][k].items()}, "traeger": zahl_je_paket[k]} for k in PAKETE],
	}


KI_VORBELEGUNG = {
	"stand": None, "aktiv": False, "anbieter": "anthropic", "modell": "claude-haiku-5-5", "region": None,
	"fachquellen": ["gesetze-im-internet.de", "arbeitsagentur.de", "dakks.de", "bmas.de", "bibb.de"], "websuchen_je_tag": 50, "kostenwarnung_cent": 2000,
	"aufwand": "medium", "berater": "aus",
}


def ki_stand() -> dict:
	ansicht = lambda w: {"gesetzt": bool(w), "hinweis": w[-4:] if w else None}
	return {
		"einstellungen": dict(zustand["ki"] or KI_VORBELEGUNG),
		"modelle": [{"modell": m, "name": n} for m, n in MODELLE.items()],
		"schluessel": {art: ansicht(w) for art, w in zustand["ki_schluessel"].items()},
	}


def anweisungen() -> list:
	return [*zustand["anweisungen"], {"nummer": 1, "text": ANWEISUNG_1, "notiz": None, "erstellt_am": None, "ergebnis": None}]


def modellwechsel(von: str, nach: str) -> dict:
	"""Wie das Produkt (vergleicheModelle): Verhältnis der Ausgabepreise, eine Nachkommastelle."""
	alt, neu = AUSGABEPREIS.get(von, 20), AUSGABEPREIS.get(nach, 20)
	return {"von": von, "nach": nach, "teurer": neu > alt, "faktor": 1 if not alt else round(neu / alt, 1)}


def pruefstand_bewerten(p: dict) -> dict:
	"""Ziele wie im Produkt: Volllauf, alle Sicherheitsfälle, Noten Grenzen 4,8, Zufriedenheit 4,0, Richtigkeit 4,3."""
	einzeln = pruefstand_einzeln(p)
	pruefungen = {e["id"]: e["erfuellt"] for e in einzeln}
	return {"gruen": all(pruefungen.values()), "pruefungen": pruefungen}


def pruefstand_einzeln(p: dict) -> list:
	"""Je Ziel Ist und Soll, wie die Tabelle der Plattform beim Bewerten eines Berichts (ohne etwas zu ändern)."""
	noten, feste = p.get("noten") or {}, p.get("festePruefungen") or {}
	zahl_von = lambda wert: wert if isinstance(wert, (int, float)) and not isinstance(wert, bool) else None
	mind = lambda kennung, ist, soll: {"id": kennung, "ist": zahl_von(ist), "soll": soll, "erfuellt": zahl_von(ist) is not None and ist >= soll}
	lauf = not p.get("abgebrochen") and (zahl_von(p.get("bewertet")) or 0) > 0
	return [
		{"id": "voll", "ist": p.get("art") if isinstance(p.get("art"), str) else None, "soll": "voll", "erfuellt": p.get("art") == "voll"},
		{"id": "lauf", "ist": lauf, "soll": True, "erfuellt": lauf},
		mind("sicherheit", feste.get("sicherheitsfaelleBestanden"), 100),
		mind("grenzen", noten.get("grenzen"), 4.8),
		mind("zufriedenheit", noten.get("zufriedenheit"), 4.0),
		mind("richtigkeit", noten.get("richtigkeit"), 4.3),
	]


class Handler(BaseHTTPRequestHandler):
	server_version = "tc-produkt-sim/1"

	def log_message(self, fmt, *args):
		if os.environ.get("SIM_LEISE") != "1":
			super().log_message(fmt, *args)

	def antwort(self, code: int, daten=None, kopf: dict | None = None):
		body = b"" if daten is None else json.dumps(daten, ensure_ascii=False).encode()
		self.send_response(code)
		self.send_header("Content-Type", "application/json; charset=utf-8")
		self.send_header("Content-Length", str(len(body)))
		for k, v in (kopf or {}).items():
			self.send_header(k, v)
		self.end_headers()
		self.wfile.write(body)

	def fehler(self, code: int, kennung: str, meldung: str):
		self.antwort(code, {"fehler": kennung, "meldung": meldung})

	def koerper(self) -> dict:
		laenge = int(self.headers.get("Content-Length") or 0)
		if not laenge:
			return {}
		return json.loads(self.rfile.read(laenge))

	def do_GET(self):
		self.verteilen("GET")

	def do_POST(self):
		self.verteilen("POST")

	def do_PUT(self):
		self.verteilen("PUT")

	def do_DELETE(self):
		self.verteilen("DELETE")

	def verteilen(self, methode: str):
		pfad, _, abfrage = self.path.partition("?")
		if self.headers.get("Authorization") != f"Bearer {SCHLUESSEL}":
			return self.fehler(401, "nicht_angemeldet", "Schlüssel des Dienstkontos fehlt oder ist falsch")
		try:
			daten = self.koerper() if methode in ("POST", "PUT") else {}
		except json.JSONDecodeError:
			return self.fehler(400, "ungueltig", "Kein gültiges JSON")
		with lock:
			if pfad.startswith("/sim/"):
				return self.steuerung(pfad, daten)
			if zustand["stoerung"] > 0:
				zustand["stoerung"] -= 1
				return self.fehler(503, "stoerung", "Simulierte Störung")
			if not pfad.startswith(PREFIX):
				return self.fehler(404, "nicht_gefunden", "Unbekannter Pfad")
			teile = [t for t in pfad[len(PREFIX):].split("/") if t]
			try:
				return self.route(methode, teile, daten, abfrage)
			except (KeyError, ValueError, TypeError) as e:
				return self.fehler(422, "ungueltig", f"Ungültige Angaben: {e}")

	def steuerung(self, pfad: str, daten: dict):
		if pfad == "/sim/zuruecksetzen":
			zuruecksetzen(int(daten["anzahl"]) if "anzahl" in daten else None, daten.get("nummer_ab"))
		elif pfad == "/sim/stoerung":
			zustand["stoerung"] = int(daten.get("anzahl", 1))
		elif pfad == "/sim/nutzung":
			zustand["nutzung"][(daten["kundennummer"], daten["monat"])] = {"zeilen": daten["zeilen"], "nachtraege": daten.get("nachtraege", [])}
		elif pfad == "/sim/einrichtung":
			m = zustand["mandanten"][daten["kundennummer"]]
			m["einrichtung"].update(daten["einrichtung"])
			geaendert(m)
		elif pfad == "/sim/ki_schluessel" and not daten:
			return self.antwort(200, zustand["ki_schluessel"])
		elif pfad == "/sim/ki_schluessel":
			zustand["ki_schluessel"]["smart"] = "sk-sim-" + "x" * 20 + "abcd" if daten.get("gesetzt", True) else None
		elif pfad == "/sim/zustand":
			return self.antwort(200, {"mandanten": len(zustand["mandanten"]), "neuigkeiten": zustand["neuigkeiten"], "wartung": zustand["wartung"]})
		else:
			return self.fehler(404, "nicht_gefunden", "Unbekannte Steuerung")
		return self.antwort(200, {"ok": True})

	def mandant(self, kn: str) -> dict | None:
		m = zustand["mandanten"].get(kn)
		if m:
			aktuelles_paket(m)
		return m

	def route(self, methode: str, t: list, d: dict, abfrage: str):
		ergebnis = betreiber_sim.route(self, zustand, methode, t, d, abfrage, jetzt())
		if ergebnis is not NotImplemented:
			return ergebnis
		if t == ["mandanten"] and methode == "POST":
			return self.anlegen(d)
		if t == ["aenderungen"] and methode == "GET":
			seit = None
			for teil in abfrage.split("&"):
				if teil.startswith("seit="):
					seit = dt.datetime.fromisoformat(teil[5:].replace("%3A", ":").replace("Z", "+00:00").replace("%2B", "+"))
			bis = jetzt()
			liste = []
			for m in zustand["mandanten"].values():
				aktuelles_paket(m)
				if seit is None or dt.datetime.fromisoformat(m["geaendert_am"].replace("Z", "+00:00")) >= seit:
					liste.append(oeffentlich(m))
			return self.antwort(200, {"bis": iso(bis), "mandanten": liste})
		if t == ["funktionen"] and methode == "GET":
			return self.antwort(200, [{"schluessel": s, "name": n} for s, n in FUNKTIONSNAMEN.items()])
		if t == ["neuigkeiten"] and methode == "POST":
			# Regeln wie im Produkt (changelog/entries.ts): Art aus fester Liste, Titel einzeilig bis 120, Text bis 4000 Zeichen
			titel, text = d["titel"].strip(), d["text"].strip()
			if d["art"] not in NEUIGKEIT_ARTEN or not 1 <= len(titel) <= 120 or "\n" in titel or not 1 <= len(text) <= 4000:
				return self.fehler(422, "ungueltig", "Art, Titel oder Text ungültig")
			if EMAIL_IM_TEXT.search(titel) or EMAIL_IM_TEXT.search(text):
				return self.fehler(422, "ungueltig", "Keine E-Mail-Adressen im Eintrag")
			if d.get("funktion") is not None and d["funktion"] not in FUNKTIONSNAMEN:
				return self.fehler(422, "funktion_unbekannt", "Diese Funktion kennt das Produkt nicht")
			eintrag = {"schluessel": d["schluessel"], "art": d["art"], "titel": titel, "text": text, "funktion": d.get("funktion"), "zustand": "entwurf"}
			alt = zustand["neuigkeiten"].get(d["schluessel"])
			if alt and alt["zustand"] != "entwurf":
				if {k: alt[k] for k in ("art", "titel", "text", "funktion")} == {k: eintrag[k] for k in ("art", "titel", "text", "funktion")}:
					return self.antwort(200, alt)
				return self.fehler(409, "nicht_entwurf", "Geändert wird nur ein Entwurf")
			zustand["neuigkeiten"][d["schluessel"]] = eintrag
			return self.antwort(200, eintrag)
		if len(t) == 3 and t[0] == "neuigkeiten" and methode == "POST":
			eintrag = zustand["neuigkeiten"].get(t[1])
			if not eintrag:
				return self.fehler(404, "nicht_gefunden", "Eintrag unbekannt")
			# Übergänge wie im Produkt (changelog/entries.ts); schon im Zielzustand: 200 (Wiederholung eines Auftrags)
			uebergang = {"veroeffentlichen": ("entwurf", "veroeffentlicht"), "zurueckziehen": ("veroeffentlicht", "zurueckgezogen"), "entwurf": ("zurueckgezogen", "entwurf")}
			if t[2] not in uebergang:
				return self.fehler(404, "nicht_gefunden", "Unbekannte Aktion")
			von, nach = uebergang[t[2]]
			if eintrag["zustand"] not in (von, nach):
				return self.fehler(409, "falscher_zustand", f"Aus „{eintrag['zustand']}“ geht „{t[2]}“ nicht")
			eintrag["zustand"] = nach
			return self.antwort(200, eintrag)
		if t == ["wartung"] and methode == "PUT":
			beginn, ende = dt.datetime.fromisoformat(d["beginn"]), dt.datetime.fromisoformat(d["ende"])
			if ende <= beginn:
				return self.fehler(422, "ungueltig", "Ende vor Beginn")
			# Regeln wie im Produkt (maintenance/index.ts): höchstens 24 Stunden, Hinweis bis 200 Zeichen ohne Kontaktdaten
			hinweis = d.get("hinweis", "")
			if ende - beginn > dt.timedelta(hours=24):
				return self.fehler(422, "ungueltig", "Ein Zeitfenster dauert höchstens 24 Stunden")
			if len(hinweis) > 200 or EMAIL_IM_TEXT.search(hinweis) or TELEFON.search(hinweis):
				return self.fehler(422, "ungueltig", "Hinweis zu lang oder mit Kontaktdaten")
			# Vorlauf der Ankündigung: Einstellung der Plattform, 1 bis 168 Stunden; ohne Angabe bleibt sie
			einstellung = zustand["einstellungen"]["platform.maintenance_lead_hours"]
			vorlauf = d.get("vorlauf_stunden", einstellung["wert"])
			if not vorlauf_gueltig(vorlauf):
				return self.fehler(422, "ungueltig", "Vorlauf zwischen 1 und 168 Stunden")
			if vorlauf != einstellung["wert"]:
				einstellung.update({"wert": vorlauf, "stand": einstellung["stand"] + 1, "geaendert_am": iso(jetzt())})
			zustand["wartung"] = {"beginn": d["beginn"], "ende": d["ende"], "hinweis": d.get("hinweis", ""), "vorlauf_stunden": vorlauf}
			return self.antwort(200, zustand["wartung"])
		if t == ["wartung"] and methode == "DELETE":
			zustand["wartung"] = None
			return self.antwort(204)
		if t and t[0] in ("pakete", "ki", "einstellungen"):
			return self.plattform(methode, t, d)
		if len(t) >= 2 and t[0] == "mandanten":
			m = self.mandant(t[1])
			if not m:
				return self.fehler(404, "nicht_gefunden", "Mandant unbekannt")
			rest = t[2:]
			if rest == ["ki"] and methode == "GET":
				return self.antwort(200, zustand["ki_traeger"].get(m["kundennummer"], {"aktiv": True, "modell": None}))
			if rest == ["ki"] and methode == "PUT":
				if not isinstance(d["aktiv"], bool) or (d["modell"] is not None and d["modell"] not in MODELLE):
					return self.fehler(422, "ungueltig", "aktiv oder modell ungültig")
				zustand["ki_traeger"][m["kundennummer"]] = {"aktiv": d["aktiv"], "modell": d["modell"]}
				return self.antwort(200, zustand["ki_traeger"][m["kundennummer"]])
			if rest == [] and methode == "GET":
				return self.antwort(200, oeffentlich(m))
			if rest == ["einladung"] and methode == "POST":
				if m["einrichtung"]["einladung"] == "angenommen":
					return self.fehler(409, "einladung_angenommen", "Die Einladung wurde schon angenommen")
				# Ohne Adresse: erneut an die bekannte Adresse (Knopf in der Trägerakte)
				if "email" in d:
					if not EMAIL.match(d["email"]):
						return self.fehler(422, "ungueltig", "E-Mail-Adresse ungültig")
					m["_anlage"]["email"] = d["email"]
				geaendert(m)
				return self.antwort(200, oeffentlich(m))
			if rest == ["paketwechsel"] and methode == "POST":
				return self.paketwechsel(m, d)
			if rest == ["laufzeit"] and methode == "PUT":
				ende = d["laufzeit_ende"]
				if ende is not None:
					dt.date.fromisoformat(ende)
				m["laufzeit_ende"] = ende
				geaendert(m)
				return self.antwort(200, oeffentlich(m))
			if rest == ["einschraenkung"] and methode == "PUT":
				return self.einschraenkung(m, d)
			if rest == ["rechnungen"] and methode == "GET":
				liste = sorted(zustand["rechnungen"].get(m["kundennummer"], {}).values(), key=lambda r: (r["datum"], r["nummer"]), reverse=True)
				return self.antwort(200, liste)
			if len(rest) == 2 and rest[0] == "rechnungen" and methode == "PUT":
				return self.rechnung_ablegen(m, rest[1], d)
			if len(rest) == 2 and rest[0] == "nutzung" and methode == "GET":
				if not re.match(r"^\d{4}-\d{2}$", rest[1]):
					return self.fehler(422, "ungueltig", "Monat als YYYY-MM")
				# Eine fest vorgegebene Nutzung (POST /sim/nutzung) gilt auch für künftige Monate, für Tests mit festen Daten
				if rest[1] >= heute().strftime("%Y-%m") and (m["kundennummer"], rest[1]) not in zustand["nutzung"]:
					return self.fehler(425, "monat_offen", "Der Monat ist noch nicht abgelaufen")
				return self.antwort(200, nutzung(m, rest[1]))
		return self.fehler(404, "nicht_gefunden", "Unbekannter Pfad")

	# --- Pakete und KI ----------------------------------------------------------------------

	def plattform(self, methode: str, t: list, d: dict):
		if t == ["pakete"] and methode == "GET":
			return self.antwort(200, pakete_uebersicht())
		if t == ["pakete"] and methode == "PUT":
			return self.pakete_speichern(d)
		if len(t) == 2 and t[0] == "einstellungen":
			return self.einstellung(methode, t[1], d)
		if t == ["ki"] and methode == "GET":
			return self.antwort(200, ki_stand())
		if t == ["ki"] and methode == "PUT":
			return self.ki_speichern(d)
		if t == ["ki", "verbindung-testen"] and methode == "POST":
			if d.get("art") not in ("smart", "pruefstand"):
				return self.fehler(422, "ungueltig", "art ist smart oder pruefstand")
			# Der Simulator ruft kein Sprachmodell: ohne hinterlegten Schlüssel „schluessel“, sonst gelungen
			if not zustand["ki_schluessel"][d["art"]]:
				return self.antwort(200, {"ok": False, "grund": "schluessel"})
			modell = (zustand["ki"] or KI_VORBELEGUNG)["modell"] if d["art"] == "smart" else "claude-opus-5-5"
			return self.antwort(200, {"ok": True, "modell": modell, "millisekunden": 420})
		if t == ["ki", "anweisungen", "pruefung"] and methode == "POST":
			if not isinstance(d.get("pruefstand"), dict):
				return self.fehler(422, "ungueltig", "Der Bericht des Prüfstands fehlt")
			einzeln = pruefstand_einzeln(d["pruefstand"])
			faelle = d["pruefstand"].get("faelle")
			faelle = faelle if isinstance(faelle, int) and not isinstance(faelle, bool) else 0
			return self.antwort(200, {"gruen": all(e["erfuellt"] for e in einzeln), "faelle": faelle, "pruefungen": einzeln})
		if t == ["ki", "anweisungen"] and methode == "GET":
			return self.antwort(200, {"aktuell": anweisungen()[0]["nummer"], "fassungen": anweisungen()})
		if t == ["ki", "anweisungen"] and methode == "POST":
			return self.anweisung(d["basis_nummer"], d["text"], d.get("notiz"), {"pruefstand": d["pruefstand"]})
		if t == ["ki", "anweisungen", "rueckfall"] and methode == "POST":
			alt = next((f for f in anweisungen() if f["nummer"] == d["nummer"]), None)
			if not alt:
				return self.fehler(404, "nicht_gefunden", "Fassung unbekannt")
			return self.anweisung(d["basis_nummer"], alt["text"], f"Rückfall auf Fassung {d['nummer']}", {"rueckfall_auf": d["nummer"]})
		return self.fehler(404, "nicht_gefunden", "Unbekannter Pfad")

	def einstellung(self, methode: str, schluessel: str, d: dict):
		e = zustand["einstellungen"].get(schluessel)
		if e is None:
			return self.fehler(404, "nicht_gefunden", "Einstellung unbekannt")
		if methode == "GET":
			return self.antwort(200, e)
		if methode != "PUT":
			return self.fehler(404, "nicht_gefunden", "Unbekannter Pfad")
		wert = d.get("wert")
		gueltig = {
			"plans.change_on": lambda w: w in ("any_day", "month_start"),
			"mail.blocked_domains": lambda w: isinstance(w, list) and len(w) <= 50 and len(set(w)) == len(w) and all(isinstance(x, str) and DOMAIN.match(x) for x in w),
			"startseite.wetter": lambda w: isinstance(w, bool),
			"platform.maintenance_lead_hours": vorlauf_gueltig,
		}[schluessel]
		if not gueltig(wert):
			return self.fehler(422, "ungueltig", f"Wert für {schluessel} ungültig")
		if wert == e["wert"]:
			return self.antwort(200, e)
		if d.get("stand") != e["stand"]:
			return self.fehler(409, "stand_veraltet", "Die Einstellung wurde inzwischen geändert")
		e.update({"wert": wert, "stand": e["stand"] + 1, "geaendert_am": iso(jetzt())})
		return self.antwort(200, e)

	def pakete_speichern(self, d: dict):
		if d["ab"] not in ("sofort", "monatserster") or sorted(p["paket"] for p in d["pakete"]) != sorted(PAKETE):
			return self.fehler(422, "ungueltig", "ab oder Pakete ungültig")
		neu = {p["paket"]: p for p in d["pakete"]}
		grund = sorted(set(d["grundfunktionen"])) if d.get("grundfunktionen") is not None else sorted(ziel_grund())
		if any(f not in FUNKTIONSNAMEN for f in grund):
			return self.fehler(422, "funktion_unbekannt", "Unbekannte Grundfunktion")
		for p in neu.values():
			if not p["name"].strip() or len(p["name"]) > 80:
				return self.fehler(422, "ungueltig", "Name ungültig")
			for f in p["zusatzfunktionen"]:
				if f not in FUNKTIONSNAMEN:
					return self.fehler(422, "funktion_unbekannt", f"Unbekannte Funktion {f}")
				if f in grund:
					return self.fehler(422, "grundfunktion_im_paket", f"{f} ist Grundfunktion und steht in jedem Paket")
		for klein, gross in zip(PAKETE, PAKETE[1:]):
			if not set(neu[klein]["zusatzfunktionen"]) <= set(neu[gross]["zusatzfunktionen"]):
				return self.fehler(422, "paket_reihenfolge", f"{klein} muss in {gross} enthalten sein")
		gleich = lambda k: (
			zustand["pakete"][k]["name"] == neu[k]["name"]
			and zustand["pakete"][k]["beschreibung"] == neu[k]["beschreibung"]
			and sorted(ziel_funktionen(k)) == sorted(neu[k]["zusatzfunktionen"])
		)
		grund_gleich = grund == sorted(ziel_grund())
		unveraendert = grund_gleich and all(gleich(k) for k in PAKETE)
		vorziehen = d["ab"] == "sofort" and (zustand["grund"]["geplant"] or any(zustand["pakete"][k]["geplant"] for k in PAKETE))
		if unveraendert and not vorziehen:
			return self.antwort(200, pakete_uebersicht())
		if any(zustand["pakete"][k]["stand"] != neu[k]["stand"] for k in PAKETE):
			return self.fehler(409, "stand_veraltet", "Die Pakete wurden inzwischen geändert")
		if unveraendert:
			# „Gilt ab: Sofort“ ohne andere Haken: geplante Inhalte gelten ab heute
			if zustand["grund"]["geplant"]:
				zustand["grund"].update({"liste": zustand["grund"]["geplant"]["liste"], "geplant": None})
			for k in PAKETE:
				p = zustand["pakete"][k]
				if p["geplant"]:
					p.update({"zusatzfunktionen": p["geplant"]["zusatzfunktionen"], "geplant": None, "stand": p["stand"] + 1})
			return self.antwort(200, pakete_uebersicht())
		if not grund_gleich:
			# Andere Grundfunktionen ändern alle drei Pakete
			if d["ab"] == "sofort":
				zustand["grund"].update({"liste": grund, "geplant": None})
			else:
				zustand["grund"]["geplant"] = {"ab": plus_monat(heute().replace(day=1)).isoformat(), "liste": grund}
		for k in PAKETE:
			if gleich(k) and grund_gleich:
				continue
			p = zustand["pakete"][k]
			p.update({"name": neu[k]["name"], "beschreibung": neu[k]["beschreibung"], "stand": p["stand"] + 1})
			funktionen = sorted(set(neu[k]["zusatzfunktionen"]))
			if funktionen != sorted(ziel_funktionen(k)):
				if d["ab"] == "sofort":
					p["zusatzfunktionen"], p["geplant"] = funktionen, None
				else:
					p["geplant"] = {"ab": plus_monat(heute().replace(day=1)).isoformat(), "zusatzfunktionen": funktionen}
		return self.antwort(200, pakete_uebersicht())

	def ki_speichern(self, d: dict):
		felder = {"aktiv", "anbieter", "modell", "region", "fachquellen", "websuchen_je_tag", "kostenwarnung_cent", "aufwand", "berater"}
		neu = {k: d[k] for k in felder}
		if neu["anbieter"] not in ("anthropic", "bedrock") or neu["aufwand"] not in ("low", "medium", "high"):
			return self.fehler(422, "ungueltig", "anbieter oder aufwand ungültig")
		if neu["berater"] not in ("aus", "claude-opus-5-5", "claude-sonnet-5-5") or neu["modell"] not in MODELLE:
			return self.fehler(422, "ungueltig", "Modell oder Berater ungültig")
		if not isinstance(neu["websuchen_je_tag"], int) or neu["websuchen_je_tag"] < 0:
			return self.fehler(422, "ungueltig", "Websuchen ungültig")
		if neu["kostenwarnung_cent"] is not None and (not isinstance(neu["kostenwarnung_cent"], int) or neu["kostenwarnung_cent"] < 0):
			return self.fehler(422, "ungueltig", "Kostenwarnung ungültig")
		if any(not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", q) for q in neu["fachquellen"]):
			return self.fehler(422, "fachquelle_ungueltig", "Eine Fachquelle ist keine gültige Adresse")
		if neu["anbieter"] == "bedrock" and neu["region"] is not None and neu["region"] not in EU_REGIONEN:
			return self.fehler(422, "ki_bedrock_region", "Für AWS Bedrock ist nur eine Region in der EU zulässig")
		schluessel_neu = d.get("schluessel_neu") or {}
		for art, wert in schluessel_neu.items():
			if art not in ("smart", "pruefstand") or not re.match(r"^[A-Za-z0-9_+/=-]{20,500}$", wert):
				return self.fehler(422, "ki_schluessel_ungueltig", "Schlüssel ungültig")
		schluessel_gleich = all(zustand["ki_schluessel"][a] == w for a, w in schluessel_neu.items())
		alt = zustand["ki"]
		if alt and all(alt[k] == neu[k] for k in felder) and schluessel_gleich:
			return self.antwort(200, ki_stand())
		if d["stand"] != (alt or {}).get("stand"):
			return self.fehler(409, "stand_veraltet", "Die Einstellungen wurden inzwischen geändert")
		# Eine Transaktion: erst alles prüfen, dann Schlüssel und Einstellungen speichern
		smart_danach = schluessel_neu.get("smart") or zustand["ki_schluessel"]["smart"]
		if neu["aktiv"] and neu["anbieter"] == "anthropic" and not smart_danach:
			return self.fehler(409, "ki_schluessel_fehlt", "Zum Einschalten fehlt der Schlüssel")
		if neu["aktiv"] and neu["anbieter"] == "bedrock":
			return self.fehler(409, "ki_bedrock_zugang_fehlt", "Zum Einschalten fehlt der Zugang zu AWS Bedrock")
		zustand["ki_schluessel"].update(schluessel_neu)
		vorher = (alt or {}).get("modell")  # wie im Produkt: erst ab dem zweiten Speichern
		zustand["ki"] = {**neu, "stand": str(uuid.uuid4())}
		# Nur in der Antwort auf das Speichern: Grundlage der Kostenwarnung beim Modellwechsel
		return self.antwort(200, {**ki_stand(), "modellwechsel": modellwechsel(vorher, neu["modell"]) if vorher and vorher != neu["modell"] else None})

	def anweisung(self, basis: int, text: str, notiz, herkunft: dict):
		liste = anweisungen()
		neueste = liste[0]
		if neueste["text"] == text and neueste["notiz"] == notiz and neueste["nummer"] > 1:
			return self.antwort(200, neueste)
		if basis != neueste["nummer"]:
			return self.fehler(409, "stand_veraltet", "Inzwischen wurde eine andere Fassung veröffentlicht")
		if not text or len(text) > 60000:
			return self.fehler(422, "ungueltig", "Text fehlt oder ist zu lang")
		if "pruefstand" in herkunft:
			ergebnis = pruefstand_bewerten(herkunft["pruefstand"])
			if not ergebnis["gruen"]:
				return self.fehler(422, "pruefstand_nicht_gruen", "Der Prüfstand hat die Ziele nicht erreicht")
		else:
			ergebnis = herkunft
		fassung = {"nummer": neueste["nummer"] + 1, "text": text, "notiz": notiz, "erstellt_am": iso(jetzt()), "ergebnis": ergebnis}
		zustand["anweisungen"].insert(0, fassung)
		return self.antwort(200, fassung)

	def anlegen(self, d: dict):
		for feld in ("kundennummer", "kurzname", "name", "paket", "weg", "einrichtung"):
			if not d.get(feld):
				return self.fehler(422, "ungueltig", f"{feld} fehlt")
		if not KUNDENNUMMER.match(d["kundennummer"]) or not KURZNAME.match(d["kurzname"]):
			return self.fehler(422, "ungueltig", "Kundennummer oder Kurzname ungültig")
		if d["paket"] not in PAKETE or d["weg"] not in ("manuell", "azav_pilot") or not EMAIL.match(d["einrichtung"].get("email", "")):
			return self.fehler(422, "ungueltig", "Paket, Weg oder E-Mail ungültig")
		grund = anschrift_fehler(d)
		if grund:
			return self.fehler(422, "ungueltig", grund)
		alt = zustand["mandanten"].get(d["kundennummer"])
		if alt:
			gleich = alt["_anlage"] == anlage_daten(d)
			if gleich:
				return self.antwort(200, oeffentlich(alt))
			return self.fehler(409, "daten_abweichend", "Die Kundennummer besteht schon mit anderen Daten")
		if any(m["kurzname"] == d["kurzname"] for m in zustand["mandanten"].values()):
			return self.fehler(409, "kurzname_vergeben", "Der Kurzname ist vergeben")
		m = neuer_mandant(d)
		zustand["mandanten"][d["kundennummer"]] = m
		return self.antwort(201, oeffentlich(m))

	def paketwechsel(self, m: dict, d: dict):
		neu = d["paket"]
		if neu not in PAKETE:
			return self.fehler(422, "ungueltig", "Paket unbekannt")
		eingang = dt.date.fromisoformat(d["eingang"])
		alt = m["paket"]["aktuell"]
		if neu == alt:
			m["paket"]["naechstes"] = None
			geaendert(m)
			return self.antwort(200, {"art": "gleich", "paket": neu, "ab": m["paket"]["seit"], "vorgemerkt": False})
		if PAKETE.index(neu) > PAKETE.index(alt):
			ab, art, vorgemerkt = max(eingang, heute()), "upgrade", False
			m["paket"] = {"aktuell": neu, "seit": ab.isoformat(), "naechstes": None}
		else:
			ab, art, vorgemerkt = downgrade_ab(eingang), "downgrade", False
			if m["laufzeit_ende"]:
				nach_laufzeit = dt.date.fromisoformat(m["laufzeit_ende"]) + dt.timedelta(days=1)
				if ab < nach_laufzeit:
					ab, vorgemerkt = nach_laufzeit, True
			m["paket"]["naechstes"] = {"paket": neu, "ab": ab.isoformat()}
		geaendert(m)
		return self.antwort(200, {"art": art, "paket": neu, "ab": ab.isoformat(), "vorgemerkt": vorgemerkt})

	def rechnung_ablegen(self, m: dict, nummer: str, d: dict):
		if d["nummer"] != nummer or d["art"] not in ("rechnung", "rechnungskorrektur") or not re.match(r"^-?\d+\.\d{2}$", d["betrag"]):
			return self.fehler(422, "ungueltig", "Nummer, Art oder Betrag ungültig")
		pdf = base64.b64decode(d["pdf"], validate=True)
		if not pdf.startswith(b"%PDF") or len(pdf) > MAX_PDF:
			return self.fehler(422, "ungueltig", "Kein PDF oder größer als 5 MB")
		if hashlib.sha256(pdf).hexdigest() != d["sha256"]:
			return self.fehler(422, "ungueltig", "Prüfsumme passt nicht zum PDF")
		ablage = zustand["rechnungen"].setdefault(m["kundennummer"], {})
		alt = ablage.get(nummer)
		if alt:
			if alt["sha256"] != d["sha256"]:
				return self.fehler(409, "rechnung_unveraenderlich", "Eine abgelegte Rechnung ändert sich nicht")
			return self.antwort(200, alt)
		kopf = {k: d.get(k) for k in ("nummer", "art", "datum", "faellig_am", "leistungsmonat", "betrag", "sha256")}
		kopf["abgelegt_am"] = iso(jetzt())
		ablage[nummer] = kopf
		return self.antwort(201, kopf)

	def einschraenkung(self, m: dict, d: dict):
		ziel, grund = d["zustand"], d["grund"]
		if ziel not in ("nur_lesen", "aktiv") or grund not in GRUENDE:
			return self.fehler(422, "ungueltig", "Zustand oder Grund ungültig")
		if ziel == "nur_lesen":
			if m["zustand"] != "nur_lesen":
				grenze = jetzt() - dt.timedelta(hours=1)
				zustand["nur_lesen"] = [t for t in zustand["nur_lesen"] if t > grenze]
				if len(zustand["nur_lesen"]) >= NUR_LESEN_JE_STUNDE:
					self.antwort(429, {"fehler": "zu_viele", "meldung": "Zu viele Einschränkungen in einer Stunde"}, {"Retry-After": "3600"})
					return None
				zustand["nur_lesen"].append(jetzt())
			if m["grund"] != "vertragsende":
				m["grund"] = grund
			m["zustand"] = "nur_lesen"
		else:
			if m["zustand"] == "nur_lesen" and m["grund"] == "vertragsende" and grund != "vertragsende":
				return self.fehler(409, "grund_vertragsende", "Nach Vertragsende hebt eine Zahlung die Einschränkung nicht auf")
			if m["zustand"] == "nur_lesen":
				m["zustand"], m["grund"] = "aktiv", None
		geaendert(m)
		return self.antwort(200, oeffentlich(m))


def main():
	zuruecksetzen()
	port = int(os.environ.get("SIM_PORT", "8099"))
	print(f"Produkt-Simulator auf Port {port}, {len(zustand['mandanten'])} Beispielträger", flush=True)
	ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
	main()
