"""Simulator: Betreiberbereich der Plattform (Trägerakte, KI-Übersicht, Meldungen, Rückmeldungen,
Löschprobelauf, Betreiberkonten), wie ihn App Control im Backoffice nutzt.

Eigene Datei, damit produkt_sim.py klein bleibt. `route()` gibt NotImplemented zurück, wenn der
Pfad nicht hierher gehört. Alle Daten sind erfunden; Namen von Personen gibt es nicht.
"""

import datetime as dt
import hashlib
import re
import uuid

ZEITZONE = re.compile(r"^[A-Za-z]+(?:/[A-Za-z0-9_+-]+)+$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MELDUNG_GRUENDE = ["sachlich_falsch", "unvollstaendig", "nicht_hilfreich", "falsche_aktion", "ton_unpassend", "sonstiges"]
RUECK_ARTEN = ["fehler", "fehlende_funktion", "bedienung_unklar", "frage"]
RUECK_ZUSTAENDE = ["NEU", "ANGENOMMEN", "ERLEDIGT", "ABGELEHNT", "ZURUECKGEZOGEN"]
RUECK_NACH = {
	"NEU": {"NEU", "ANGENOMMEN", "ERLEDIGT", "ABGELEHNT"},
	"ANGENOMMEN": {"ANGENOMMEN", "ERLEDIGT", "ABGELEHNT"},
	"ERLEDIGT": {"ERLEDIGT", "ANGENOMMEN"},
	"ABGELEHNT": {"ABGELEHNT", "ANGENOMMEN"},
	"ZURUECKGEZOGEN": {"ZURUECKGEZOGEN"},
}
ABLEHNUNG = {"nicht_umsetzbar", "doppelt", "kein_fehler", "sonstiges"}
LOESCH_TABELLEN = [
	("platform_audit_log", "keep", True), ("platform_sessions", "delete", True), ("operator_login_attempts", "delete", True),
	("platform_mail_outbox", "anonymize", False), ("smart_usage_daily", "pseudonymize", False), ("setup_round_reports", "delete", None),
]


def _zahl(seed: str, unten: int, oben: int) -> int:
	return unten + int(hashlib.sha256(seed.encode()).hexdigest(), 16) % (oben - unten + 1)


def vorbelegen(zustand: dict, jetzt: dt.datetime) -> None:
	"""Wird nach jedem Zurücksetzen aufgerufen."""
	zustand["akte"] = {}
	kns = list(zustand.get("mandanten", {}))
	traeger = lambda i: kns[i % len(kns)] if kns else None
	zustand["betreiber"] = [
		{"id": str(uuid.UUID(int=1)), "name": "Betrieb Eins", "email": "betrieb1@example.invalid", "zwei_faktor": "app",
		 "zuletzt_angemeldet": (jetzt - dt.timedelta(hours=3)).isoformat(), "aktiv": True, "eigenes": True},
		{"id": str(uuid.UUID(int=2)), "name": "Betrieb Zwei", "email": "betrieb2@example.invalid", "zwei_faktor": "app",
		 "zuletzt_angemeldet": (jetzt - dt.timedelta(days=2)).isoformat(), "aktiv": True, "eigenes": False},
		{"id": str(uuid.UUID(int=3)), "name": "Betrieb Alt", "email": "betrieb3@example.invalid", "zwei_faktor": "keiner",
		 "zuletzt_angemeldet": None, "aktiv": False, "eigenes": False},
	]
	zustand["ki_meldungen"] = [
		{"id": str(uuid.UUID(int=100 + i)), "kundennummer": traeger(i), "grund": MELDUNG_GRUENDE[i % 6],
		 "frage": f"Beispielfrage {i + 1}: Wie viele Teilnahmen enden diesen Monat?",
		 "antwort": f"Beispielantwort {i + 1} von Smart.", "notiz": "Zahl stimmt nicht." if i % 2 == 0 else None,
		 "erstellt_am": (jetzt - dt.timedelta(days=i)).isoformat(), "erledigt": i >= 3}
		for i in range(5)
	]
	zustand["rueckmeldungen"] = [
		{"id": str(uuid.UUID(int=200 + i)), "kundennummer": traeger(i + 1), "art": RUECK_ARTEN[i % 4],
		 "angaben": {"titel": f"Beispielrückmeldung {i + 1}", "ziel": "Liste schneller filtern", "heute": "Filter fehlt",
		             "erwartet": "Filter nach Standort", "schritte": None, "haeufigkeit": ["taeglich", "woechentlich", "selten"][i % 3]},
		 "seite": ["participants", "courses", None][i % 3], "release": "2026.12.1", "rolle": "Verwaltung", "blockiert": i == 0,
		 "modul": None, "groesse": None, "unklar": False, "dringend": i == 1, "fehlercodes": [], "werkzeuge": [],
		 "zustand": "NEU", "prioritaet": None, "ablehnungsgrund": None, "was_ist_neu": None, "version": 1,
		 "erstellt_am": (jetzt - dt.timedelta(days=i)).isoformat(), "gruppe": 1 + i % 2}
		for i in range(4)
	]
	zustand["loeschprobelauf"] = None
	zustand["antraege"] = []


SCHRITTE = [
	("lists", "Kostenträger und Sachbearbeitung", [("funding_bodies", "Kostenträger"), ("caseworkers", "Sachbearbeiter")]),
	("master_data", "Standorte, Maßnahmen und Mitarbeitende", [("azav_locations", "Standorte (AZAV Pilot)"), ("azav_measures", "Maßnahmen (AZAV Pilot)"),
	                                                          ("azav_staff", "Mitarbeitende (AZAV Pilot)")]),
	("participants", "Personen und Teilnahmen mit Status", [("azav_participants", "Personen (AZAV Pilot)"), ("azav_enrollments", "Teilnahmen (AZAV Pilot)"),
	                                                       ("azav_notes", "Notizen (AZAV Pilot)"), ("azav_session_history", "Sitzungsverlauf (AZAV Pilot)"),
	                                                       ("azav_attributes", "Zusatzfelder (AZAV Pilot)"), ("azav_attribute_values", "Werte der Zusatzfelder (AZAV Pilot)"),
	                                                       ("azav_enrollment_extras", "Ergänzungen der Teilnahmen (AZAV Pilot)")]),
	("vouchers", "Gutscheine und UE-Saldo zum Stichtag", [("azav_vouchers", "Gutscheine (AZAV Pilot)"), ("azav_ue_balance", "UE-Saldo zum Stichtag (AZAV Pilot)"),
	                                                     ("azav_education_vouchers", "Bildungsgutscheine (AZAV Pilot)")]),
	("courses", "Kurse mit Kurstagen und Anwesenheit", [("azav_courses", "Kurse (AZAV Pilot)"), ("azav_course_days", "Kurstage (AZAV Pilot)"),
	                                                   ("azav_course_enrollments", "Kurseinschreibungen (AZAV Pilot)"),
	                                                   ("azav_course_attendances", "Kursanwesenheiten (AZAV Pilot)"), ("azav_course_notes", "Kursnotizen (AZAV Pilot)")]),
	("archive", "Altnachweise als Archiv", []),
]


def akte(zustand: dict, m: dict) -> dict:
	"""Angaben der Trägerakte, die der laufende Abgleich nicht liefert (Aufbau wie die Trägerakte der Plattform)."""
	kn = m["kundennummer"]
	a = zustand["akte"].setdefault(kn, {})
	ein = m["einrichtung"]
	zugang = a.get("zugang") or ("aktiv" if ein.get("einladung") == "angenommen" else "eingeladen")
	monat_anfragen = _zahl(kn + "ki", 0, 900)
	fertig = ein.get("stand") == "abgeschlossen"
	zahlen = m.get("zahlen") or {}
	ma = int(zahlen.get("mitarbeitende") or 0)
	punkte = {
		"profil": {"erfuellt": fertig},
		"standorte": {"erfuellt": bool(zahlen.get("standorte")), "aktiv": int(zahlen.get("standorte") or 0)},
		"massnahmen": {"erfuellt": fertig, "aktiv": 1 if fertig else 0},
		"preise": {"erfuellt": fertig, "ohne_preis": 0},
		"konten": {"erfuellt": ma >= 2, "aktiv": ma, "mindestens": 2, "ohne_rolle": 0, "offene_einladungen": 0},
		"rechte": {"erfuellt": fertig, "konten": 1 if fertig else 0},
		"stichtag": {"erfuellt": False, "datum": None},
	}
	ki_eigen = zustand["ki_traeger"].get(kn, {"aktiv": True})
	heute = dt.date.today()
	return {
		"kundennummer": kn,
		"stand": _stand(m),
		"name": m["name"],
		"kurzname": m["kurzname"],
		"zeitzone": a.get("zeitzone", "Europe/Berlin"),
		"angelegt_am": a.get("angelegt_am") or m["paket"]["seit"],
		"weg": m.get("_anlage", {}).get("weg") or "manuell",
		"zugang": {"stand": zugang, "verwaltende": a.get("verwaltende", 1), "alle_rechte": True,
		           "notfallweg_moeglich": a.get("verwaltende", 1) <= 1},
		"pruefpunkte": {"offen": sum(1 for p in punkte.values() if not p["erfuellt"]), "gesamt": 7, "punkte": punkte},
		"voraussetzungen": {"traeger": m["zustand"] in ("aktiv", "test"), "uebernahmekonten": 1 if fertig else 0,
		                    "stichtag": None, "laufkennung": False},
		"quellen": [{"id": "azav_pilot", "label": "AZAV Pilot", "schritte": [
			{"id": sid, "label": label, "ausserhalb": not arten, "arten": [
				{"art": art, "label": name, "verfuegbar": True, "zustand": "OPEN", "zeitpunkt": None, "laeufe": 0, "angewendet": 0,
				 "angelegt": 0, "geaendert": 0} for art, name in arten]}
			for sid, label, arten in SCHRITTE]}],
		"grunddaten": a.get("grunddaten"),
		"loeschen": {
			"test": m["zustand"] == "test",
			"aufbewahrung": m["zustand"] != "test",
			"uebergabe": a.get("uebergabe") or {"erfasst": False, "weg": None, "am": None, "nachweis": False},
			"zahlen": {"konten": ma + 1, "teilnehmer": int(zahlen.get("teilnehmende") or 0), "teilnahmen": int(zahlen.get("teilnehmende") or 0),
			           "dateien": _zahl(kn + "d", 0, 40), "runden": 1},
		},
		"smart": {"aktiv": ki_eigen["aktiv"], "modell": ki_eigen.get("modell"), "standardmodell": (zustand.get("ki") or {}).get("modell") or "claude-haiku-5-5",
		          "global_aktiv": bool((zustand.get("ki") or {}).get("aktiv")), "anfragen_monat": monat_anfragen,
		          "kosten_mikro_usd": monat_anfragen * 3100, "aktive_nutzer": _zahl(kn + "n", 0, 9),
		          "verlauf": [{"tag": (heute - dt.timedelta(days=i)).isoformat(), "anfragen": _anfragen(kn, heute - dt.timedelta(days=i)) if ki_eigen["aktiv"] else 0}
		                      for i in range(6, -1, -1)]},
	}


def _stand(m: dict) -> str:
	return m.get("geaendert_am") or "0"


AKTE_PFADE = {"akte", "zustand", "stammdaten", "zugang", "verwaltung", "vorlagenrollen", "antraege", "uebernahme", "loeschbestaetigung", "uebergabe"}
ANTRAGSARTEN = ("notfallweg", "zugang_zuruecksetzen", "einrichtung_zuruecksetzen", "loeschen")


def _antrag_aussen(x: dict) -> dict:
	"""Antrag ohne den Inhalt des PDFs."""
	aussen = {k: v for k, v in x.items() if k != "pdf"}
	aussen["pdf_da"] = bool(x.get("pdf"))
	return aussen


def _antrag_neu(h, zustand, m, a, d, jetzt):
	"""Vier Augen, Schritt 1: Person A beantragt und benennt die zweite Person. Das Produkt hält den Antrag."""
	import base64

	person = h.headers.get("X-Betreiber").strip().lower()
	art, zweite = d.get("art"), (d.get("zweite_person") or "").strip().lower()
	if art not in ANTRAGSARTEN:
		return h.fehler(422, "ungueltig", "Art des Antrags unbekannt")
	if not zweite:
		return h.fehler(422, "ungueltig", "Zweite Person fehlt")
	if zweite == person:
		return h.fehler(409, "own_account", "Antrag und Freigabe brauchen zwei verschiedene Personen")
	if any(x["kundennummer"] == m["kundennummer"] and x["art"] == art and x["zustand"] == "wartet" for x in zustand["antraege"]):
		return h.fehler(409, "schon_beantragt", "Für diesen Träger wartet schon ein solcher Antrag")
	if art in ("einrichtung_zuruecksetzen", "loeschen") and d.get("bestaetigung") != m["kurzname"]:
		return h.fehler(422, "bestaetigung_falsch", "Zur Bestätigung den Kurznamen eintragen")
	if art == "zugang_zuruecksetzen" and a.get("verwaltende", 1) <= 1:
		return h.fehler(409, "freigabe_fehlt", "Für die erste verwaltende Person liegt keine Freigabe vor")
	pdf = None
	if art == "notfallweg":
		antrag = d.get("antrag") or {}
		if not antrag.get("vertretung") or not antrag.get("datum") or not antrag.get("abgeglichen") or not antrag.get("pdf"):
			return h.fehler(422, "ungueltig", "Antrag, PDF oder Abgleich fehlt")
		try:
			pdf = base64.b64decode(antrag["pdf"], validate=True)
		except ValueError:
			return h.fehler(422, "ungueltig", "PDF nicht lesbar")
		if not pdf.startswith(b"%PDF") or len(pdf) > 10 * 1024 * 1024:
			return h.fehler(422, "ungueltig", "Nur PDF bis 10 MB")
	x = {"id": str(uuid.uuid4()), "kundennummer": m["kundennummer"], "art": art, "zustand": "wartet",
	     "beantragt_von": person, "zweite_person": zweite, "beantragt_am": jetzt.isoformat(), "erledigt_am": None,
	     "grund": (d.get("grund") or "")[:500] or None, "ergebnis": None, "pdf": pdf,
	     "antrag": {k: v for k, v in (d.get("antrag") or {}).items() if k in ("vertretung", "datum", "abgeglichen")} or None}
	zustand["antraege"].append(x)
	return h.antwort(201, _antrag_aussen(x))


def _uebergabe(h, m, a, d, jetzt):
	"""Übergabe der Daten vor dem Löschen: Weg, Tag bis heute, Nachweis als PDF wahlweise. Prüfpunkt, kein Sperrgrund."""
	import base64

	if m["zustand"] == "test":
		return h.fehler(409, "nicht_noetig", "Bei Testträgern ist keine Übergabe nötig")
	weg, am = d.get("weg"), d.get("am")
	if weg not in ("EXPORT", "VERZICHT"):
		return h.fehler(422, "ungueltig", "Weg der Übergabe unbekannt")
	try:
		tag = dt.date.fromisoformat(am or "")
	except ValueError:
		return h.fehler(422, "ungueltig", "Tag der Übergabe fehlt")
	if tag > jetzt.date():
		return h.fehler(422, "ungueltig", "Der Tag der Übergabe liegt in der Zukunft")
	nachweis = False
	if d.get("nachweis_pdf"):
		try:
			pdf = base64.b64decode(d["nachweis_pdf"], validate=True)
		except ValueError:
			return h.fehler(422, "ungueltig", "PDF nicht lesbar")
		if not pdf.startswith(b"%PDF") or len(pdf) > 10 * 1024 * 1024:
			return h.fehler(422, "ungueltig", "Nur PDF bis 10 MB")
		nachweis = True
	a["uebergabe"] = {"erfasst": True, "weg": weg, "am": tag.isoformat(), "nachweis": nachweis}
	return h.antwort(201, a["uebergabe"])


def _ausfuehren(zustand, m, a, x, jetzt) -> dict:
	"""Vier Augen, Schritt 2: mit der Bestätigung der zweiten Person ausführen."""
	if x["art"] in ("notfallweg", "zugang_zuruecksetzen"):
		a["zugang"] = "eingeladen"
		m["einrichtung"]["einladung"] = "offen"
		return {"zugang": "eingeladen", "gueltig_bis": (jetzt + dt.timedelta(hours=72)).isoformat(),
		        "mail": "erfasst" if m["zustand"] == "test" else "gesendet"}
	if x["art"] == "einrichtung_zuruecksetzen":
		m["einrichtung"] = {"stand": "eingeladen", "schritt": None, "einladung": "offen", "erste_ue_am": None}
		m["zahlen"] = {"mitarbeitende": 0, "teilnehmende": 0, "standorte": 0}
		m["standorte"] = []
		a.update({"verwaltende": 0, "zugang": "kein"})
		return {"zurueckgesetzt": True}
	bestaetigung = {"kurzname": m["kurzname"], "geloescht_am": jetzt.isoformat(), "beantragt_von": x["beantragt_von"],
	                "uebergabe": a.get("uebergabe"),
	                "freigegeben_von": x["zweite_person"], "zahlen": {"konten": 3, "dateien": 0, "zeilen": 120}}
	m.update({"zustand": "gesperrt", "name": "Gelöschter Träger", "zahlen": {"mitarbeitende": 0, "teilnehmende": 0, "standorte": 0}, "standorte": []})
	m["_geloescht"] = bestaetigung
	return {"geloescht": True, "zahlen": bestaetigung["zahlen"]}


def _anfragen(kn: str, tag: dt.date) -> int:
	return _zahl(f"{kn}/{tag.isoformat()}", 0, 40)


def ki_nutzung(zustand: dict, heute: dt.date) -> dict:
	mandanten = list(zustand["mandanten"].values())
	ki = zustand["ki"] or {}
	modell_global = ki.get("modell") or "claude-haiku-5-5"
	monat_start = heute.replace(day=1)
	vormonat_ende = monat_start - dt.timedelta(days=1)
	vormonat_start = vormonat_ende.replace(day=1)

	def summe(kn, von, bis):
		tage = (bis - von).days + 1
		return sum(_anfragen(kn, von + dt.timedelta(days=i)) for i in range(tage))

	zeilen, gesamt, vor = [], 0, 0
	for m in mandanten:
		kn = m["kundennummer"]
		eigen = zustand["ki_traeger"].get(kn, {"aktiv": True, "modell": None})
		anfragen = summe(kn, monat_start, heute) if eigen["aktiv"] else 0
		gesamt += anfragen
		vor += summe(kn, vormonat_start, vormonat_ende) if eigen["aktiv"] else 0
		zeilen.append({"kundennummer": kn, "name": m["name"], "paket": m["paket"]["aktuell"], "aktiv": eigen["aktiv"],
		               "modell": eigen.get("modell") or modell_global, "anfragen": anfragen, "kosten_mikro_usd": anfragen * 3100})
	for z in zeilen:
		z["anteil"] = round(100 * z["anfragen"] / gesamt, 1) if gesamt else 0
	verlauf = []
	for i in range(13, -1, -1):
		tag = heute - dt.timedelta(days=i)
		verlauf.append({"tag": tag.isoformat(), "anfragen": sum(_anfragen(m["kundennummer"], tag) for m in mandanten
		                                                       if zustand["ki_traeger"].get(m["kundennummer"], {"aktiv": True})["aktiv"])})
	return {
		"monat": heute.strftime("%Y-%m"),
		"global_modell": modell_global,
		"global_aktiv": bool(ki.get("aktiv")),
		"summe": {"anfragen": gesamt, "kosten_mikro_usd": gesamt * 3100, "websuchen": gesamt // 7},
		"vormonat": {"anfragen": vor, "kosten_mikro_usd": vor * 3100, "websuchen": vor // 7},
		"traeger_mit_nutzung": sum(1 for z in zeilen if z["anfragen"] > 0),
		"traeger_gesamt": len(zeilen),
		"je_traeger": sorted(zeilen, key=lambda z: -z["anfragen"]),
		"verlauf": verlauf,
	}


def _name(zustand: dict, kn):
	m = zustand["mandanten"].get(kn) if kn else None
	return m["name"] if m else ""


def route(h, zustand: dict, methode: str, t: list, d: dict, abfrage: str, jetzt: dt.datetime):
	"""Pfade des Betreiberbereichs. `h` ist der Handler (antwort, fehler)."""
	if "akte" not in zustand:
		vorbelegen(zustand, jetzt)
	eigen = (len(t) >= 3 and t[0] == "mandanten" and t[2] in AKTE_PFADE) or t[:2] in (["ki", "nutzung"], ["ki", "meldungen"], ["ki", "rueckmeldungen"]) \
		or (t and t[0] in ("loeschprobelauf", "betreiber"))
	if not eigen:
		return NotImplemented
	if methode in ("POST", "PUT", "DELETE") and not (h.headers.get("X-Betreiber") or "").strip():
		return h.fehler(400, "betreiber_fehlt", "Kopf X-Betreiber (angemeldete Person des Backoffice) fehlt")
	if len(t) >= 3 and t[0] == "mandanten":
		m = zustand["mandanten"].get(t[1])
		if not m:
			return NotImplemented
		return _akte_route(h, zustand, m, methode, t[2:], d, jetzt)
	if t == ["ki", "nutzung"] and methode == "GET":
		return h.antwort(200, ki_nutzung(zustand, jetzt.date()))
	if t == ["ki", "meldungen"] and methode == "GET":
		return h.antwort(200, [{**x, "traeger": _name(zustand, x["kundennummer"])} for x in zustand["ki_meldungen"]])
	if len(t) == 4 and t[:2] == ["ki", "meldungen"] and t[3] == "erledigt" and methode == "POST":
		x = next((x for x in zustand["ki_meldungen"] if x["id"] == t[2]), None)
		if not x:
			return h.fehler(404, "nicht_gefunden", "Meldung unbekannt")
		x["erledigt"] = True
		return h.antwort(200, x)
	if t == ["ki", "rueckmeldungen"] and methode == "GET":
		eintraege = [{**x, "traeger": _name(zustand, x["kundennummer"])} for x in zustand["rueckmeldungen"]]
		gruppen = {}
		for x in eintraege:
			g = gruppen.setdefault(x["gruppe"], {"nr": x["gruppe"], "titel": x["angaben"]["titel"], "art": x["art"], "seite": x["seite"], "anzahl": 0, "traeger": 0})
			g["anzahl"] += 1
			g["traeger"] = len({y["kundennummer"] for y in eintraege if y["gruppe"] == x["gruppe"]})
		return h.antwort(200, {"eintraege": eintraege, "gruppen": list(gruppen.values())})
	if len(t) == 4 and t[:2] == ["ki", "rueckmeldungen"] and methode == "POST" and t[3] in ("bearbeiten", "loeschen"):
		x = next((x for x in zustand["rueckmeldungen"] if x["id"] == t[2]), None)
		if not x:
			return h.fehler(404, "nicht_gefunden", "Rückmeldung unbekannt")
		if t[3] == "loeschen":
			if len((d.get("grund") or "").strip()) < 3:
				return h.fehler(422, "ungueltig", "Grund des Löschens fehlt")
			zustand["rueckmeldungen"].remove(x)
			return h.antwort(200, {"geloescht": True})
		if t[3] == "bearbeiten":
			if d["version"] != x["version"]:
				return h.fehler(409, "stand_veraltet", "Die Rückmeldung wurde inzwischen geändert")
			ziel = d["zustand"]
			if ziel not in RUECK_NACH[x["zustand"]]:
				return h.fehler(422, "ungueltig", "Dieser Wechsel des Zustands ist nicht möglich")
			if ziel == "ABGELEHNT" and d.get("ablehnungsgrund") not in ABLEHNUNG:
				return h.fehler(422, "ungueltig", "Grund der Ablehnung fehlt")
			if d.get("prioritaet") is not None and d["prioritaet"] not in (1, 2, 3, 4, 5):
				return h.fehler(422, "ungueltig", "Priorität 1 bis 5")
			x.update({"zustand": ziel, "prioritaet": d.get("prioritaet"), "ablehnungsgrund": d.get("ablehnungsgrund") if ziel == "ABGELEHNT" else None,
			          "modul": d.get("modul"), "groesse": d.get("groesse"), "was_ist_neu": d.get("was_ist_neu"), "version": x["version"] + 1})
			return h.antwort(200, x)
	if t == ["ki", "rueckmeldungen", "paket"] and methode == "POST":
		auswahl = [x for x in zustand["rueckmeldungen"] if x["id"] in set(d["ids"])]
		if not auswahl:
			return h.fehler(422, "ungueltig", "Keine Rückmeldung gewählt")
		return h.antwort(200, {"erstellt_am": jetzt.isoformat(), "anzahl": len(auswahl), "eintraege": auswahl})
	if t == ["loeschprobelauf"] and methode == "GET":
		zustand["loeschprobelauf"] = {
			"lauf_am": jetzt.isoformat(),
			"tabellen": [
				{"tabelle": n, "behandlung": b, "faellig": None if f is None else _zahl(n + jetzt.date().isoformat(), 0, 250),
				 "stichtag": None if f is None else (jetzt.date() - dt.timedelta(days=365)).isoformat(), "freigegeben": bool(f)}
				for n, b, f in LOESCH_TABELLEN
			],
		}
		return h.antwort(200, zustand["loeschprobelauf"])
	if t == ["betreiber"] and methode == "GET":
		return h.antwort(200, zustand["betreiber"])
	if len(t) == 3 and t[0] == "betreiber" and t[2] == "deaktivieren" and methode == "POST":
		konto = next((k for k in zustand["betreiber"] if k["id"] == t[1]), None)
		if not konto:
			return h.fehler(404, "nicht_gefunden", "Betreiberkonto unbekannt")
		if konto["eigenes"]:
			return h.fehler(409, "eigenes_konto", "Das Konto des Backoffice lässt sich nicht deaktivieren")
		if konto["aktiv"] and sum(1 for k in zustand["betreiber"] if k["aktiv"]) <= 1:
			return h.fehler(409, "letztes_konto", "Das letzte aktive Betreiberkonto lässt sich nicht deaktivieren")
		konto["aktiv"] = False
		return h.antwort(200, konto)
	return NotImplemented


def _akte_route(h, zustand, m, methode, rest, d, jetzt):
	kn = m["kundennummer"]
	a = zustand["akte"].setdefault(kn, {})

	def geaendert():
		m["geaendert_am"] = jetzt.isoformat().replace("+00:00", "Z")

	if rest == ["loeschbestaetigung"] and methode == "GET":
		if not m.get("_geloescht"):
			return h.fehler(409, "nicht_geloescht", "Der Träger ist nicht gelöscht")
		return h.antwort(200, m["_geloescht"])
	if m.get("_geloescht"):
		return h.fehler(404, "nicht_gefunden", "Mandant gelöscht")
	if rest == ["akte"] and methode == "GET":
		return h.antwort(200, akte(zustand, m))
	if rest in (["zustand"], ["stammdaten"]) and methode in ("POST", "PUT") and d.get("stand") != _stand(m):
		return h.fehler(409, "stand_veraltet", "Der Träger wurde inzwischen geändert")
	if rest == ["zustand"] and methode == "POST":
		aktion = d["aktion"]
		if aktion == "sperren":
			if m["zustand"] == "gesperrt":
				return h.fehler(409, "schon_gesperrt", "Der Träger ist schon gesperrt")
			a["vor_sperre"] = m["zustand"]
			m["zustand"] = "gesperrt"
		elif aktion == "entsperren":
			if m["zustand"] != "gesperrt":
				return h.fehler(409, "nicht_gesperrt", "Der Träger ist nicht gesperrt")
			if d.get("ziel") not in ("aktiv", "test"):
				return h.fehler(422, "ungueltig", "Zustand nach dem Entsperren fehlt")
			m["zustand"] = d["ziel"]
		elif aktion == "freischalten":
			if m["zustand"] != "test":
				return h.fehler(409, "kein_testtraeger", "Nur ein Testträger lässt sich freischalten")
			m["zustand"] = "aktiv"
		else:
			return h.fehler(422, "ungueltig", "Aktion unbekannt")
		geaendert()
		return h.antwort(200, {"zustand": m["zustand"]})
	if rest == ["stammdaten"] and methode == "PUT":
		name, zone = (d.get("name") or "").strip(), d.get("zeitzone")
		if not name or len(name) > 200 or "@" in name:
			return h.fehler(422, "ungueltig", "Name fehlt oder ist ungültig")
		if zone is not None and not ZEITZONE.match(zone):
			return h.fehler(422, "zeitzone_ungueltig", "Zeitzone unbekannt")
		if zone is not None and zone != a.get("zeitzone", "Europe/Berlin") and m["einrichtung"].get("erste_ue_am"):
			return h.fehler(409, "zeitzone_gesperrt", "Der Träger hat schon Daten mit Ortsbezug")
		m["name"] = name
		if zone is not None:
			a["zeitzone"] = zone
		geaendert()
		return h.antwort(200, akte(zustand, m))
	if rest == ["zugang"] and methode == "POST":
		aktion = d["aktion"]
		if aktion in ("link", "code"):
			if m["einrichtung"].get("einladung") == "angenommen" and a.get("zugang") != "eingeladen":
				return h.fehler(409, "zugang_aktiv", "Die Person hat ihren Zugang schon eingerichtet")
			gueltig = jetzt + (dt.timedelta(minutes=30) if aktion == "code" else dt.timedelta(hours=72))
			wert = (f"https://sim.example.invalid/einladung/{uuid.uuid4().hex}" if aktion == "link"
			        else "-".join(uuid.uuid4().hex[i:i + 4].upper() for i in (0, 4, 8)))
			return h.antwort(200, {"art": aktion, "wert": wert, "gueltig_bis": gueltig.isoformat()})
		return h.fehler(422, "ungueltig", "Aktion unbekannt")
	if rest == ["verwaltung"] and methode == "GET":
		anzahl = a.get("verwaltende", 1)
		return h.antwort(200, {"verwaltende": anzahl, "alle_rechte": True, "noetig": anzahl == 0})
	if rest == ["verwaltung"] and methode == "POST":
		if a.get("verwaltende", 1) > 0:
			return h.fehler(409, "nicht_noetig", "Der Träger hat eine verwaltende Person")
		if d.get("modus") == "neu" and (not d.get("name") or not EMAIL.match(d.get("email") or "")):
			return h.fehler(422, "ungueltig", "Name oder E-Mail-Adresse fehlt")
		a["verwaltende"] = 1
		a["zugang"] = "eingeladen" if d.get("modus") == "neu" else "aktiv"
		geaendert()
		return h.antwort(200, {"verwaltende": 1})
	if rest == ["vorlagenrollen"] and methode == "GET":
		neu = 0 if a.get("vorlagen_abgeglichen") else 4
		return h.antwort(200, {"rollen": 2 if neu else 0, "neue_rechte": neu})
	if rest == ["vorlagenrollen"] and methode == "POST":
		a["vorlagen_abgeglichen"] = True
		return h.antwort(200, {"rollen": 0, "neue_rechte": 0})
	if rest == ["antraege"] and methode == "GET":
		return h.antwort(200, [_antrag_aussen(x) for x in zustand["antraege"] if x["kundennummer"] == kn])
	if rest == ["antraege"] and methode == "POST":
		return _antrag_neu(h, zustand, m, a, d, jetzt)
	if len(rest) == 3 and rest[0] == "antraege":
		x = next((x for x in zustand["antraege"] if x["id"] == rest[1] and x["kundennummer"] == kn), None)
		if not x:
			return h.fehler(404, "nicht_gefunden", "Antrag unbekannt")
		if x["zustand"] != "wartet":
			return h.fehler(409, "nicht_offen", "Der Antrag wartet nicht mehr")
		person = h.headers.get("X-Betreiber").strip().lower()
		if rest[2] in ("bestaetigen", "ablehnen"):
			if person == x["beantragt_von"]:
				return h.fehler(409, "own_account", "Antrag und Freigabe brauchen zwei verschiedene Personen")
			if person != x["zweite_person"]:
				return h.fehler(403, "nicht_angefragt", "Bestätigen kann nur die angefragte Person")
		if rest[2] == "abbrechen" and person != x["beantragt_von"]:
			return h.fehler(403, "nicht_antragsteller", "Abbrechen kann nur die Person, die beantragt hat")
		if rest[2] == "ablehnen":
			x.update({"zustand": "abgelehnt", "erledigt_am": jetzt.isoformat()})
			return h.antwort(200, _antrag_aussen(x))
		if rest[2] == "abbrechen":
			x.update({"zustand": "abgebrochen", "erledigt_am": jetzt.isoformat()})
			return h.antwort(200, _antrag_aussen(x))
		if rest[2] == "bestaetigen":
			x["ergebnis"] = _ausfuehren(zustand, m, a, x, jetzt)
			x.update({"zustand": "ausgefuehrt", "erledigt_am": jetzt.isoformat()})
			geaendert()
			return h.antwort(200, _antrag_aussen(x))
	if rest == ["uebergabe"] and methode == "POST":
		return _uebergabe(h, m, a, d, jetzt)
	if rest == ["uebernahme", "bericht"] and methode == "GET":
		zeilen = ["Schritt;Art;Zustand;Läufe;Angewendet;Angelegt;Geändert"] + [
			f"{st['label']};{u['label']};{u['zustand']};{u['laeufe']};{u['angewendet']};{u['angelegt']};{u['geaendert']}"
			for st in akte(zustand, m)["quellen"][0]["schritte"] for u in st["arten"]]
		return h.antwort(200, {"dateiname": f"uebernahme-{m['kurzname']}.csv", "csv": "\n".join(zeilen) + "\n"})
	return NotImplemented
