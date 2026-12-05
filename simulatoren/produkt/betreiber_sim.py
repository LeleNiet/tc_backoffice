"""Simulator: KI-Seiten der Plattform (Übersicht, Meldungen, Rückmeldungen), wie App Control im Backoffice
sie nutzt.

Eigene Datei, damit produkt_sim.py klein bleibt. `route()` gibt NotImplemented zurück, wenn der
Pfad nicht hierher gehört. Alle Daten sind erfunden; Namen von Personen gibt es nicht.
"""

import datetime as dt
import hashlib
import re
import uuid

MELDUNG_GRUENDE = ["sachlich_falsch", "unvollstaendig", "nicht_hilfreich", "falsche_aktion", "ton_unpassend", "sonstiges"]
RUECK_ARTEN = ["fehler", "fehlende_funktion", "bedienung_unklar", "frage"]
RUECK_ZUSTAENDE = ["NEU", "ANGENOMMEN", "ERLEDIGT", "ABGELEHNT", "ZURUECKGEZOGEN"]
# Erlaubte Wechsel wie im Produkt (rueckmeldung/betreiber.ts, WECHSEL); derselbe Zustand ändert nur die übrigen Angaben
RUECK_NACH = {
	"NEU": {"NEU", "ANGENOMMEN", "ERLEDIGT", "ABGELEHNT"},
	"ANGENOMMEN": {"ANGENOMMEN", "ERLEDIGT", "ABGELEHNT"},
	"ERLEDIGT": {"ERLEDIGT", "ANGENOMMEN"},
	"ABGELEHNT": {"ABGELEHNT", "ANGENOMMEN"},
	"ZURUECKGEZOGEN": set(),
}
ABLEHNUNG = {"nicht_umsetzbar", "doppelt", "kein_fehler", "sonstiges"}
GROESSEN = {"klein", "mittel", "gross"}
MODUL = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")


def _zahl(seed: str, unten: int, oben: int) -> int:
	return unten + int(hashlib.sha256(seed.encode()).hexdigest(), 16) % (oben - unten + 1)


def vorbelegen(zustand: dict, jetzt: dt.datetime) -> None:
	"""Wird nach jedem Zurücksetzen aufgerufen."""
	kns = list(zustand.get("mandanten", {}))
	traeger = lambda i: kns[i % len(kns)] if kns else None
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
		 "modul": None, "groesse": None, "unklar": i == 2, "dringend": i == 1,
		 "fehlercodes": ["zeitueberschreitung"] if i == 0 else [], "werkzeuge": ["teilnahmen_suchen"] if i < 2 else [],
		 "zustand": "NEU", "prioritaet": None, "ablehnungsgrund": None, "was_ist_neu": None, "version": 1,
		 "erstellt_am": (jetzt - dt.timedelta(days=i)).isoformat(), "gruppe": 1 + i % 2}
		for i in range(4)
	]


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
	if "ki_meldungen" not in zustand:
		vorbelegen(zustand, jetzt)
	if t[:2] not in (["ki", "nutzung"], ["ki", "meldungen"], ["ki", "rueckmeldungen"]):
		return NotImplemented
	if methode in ("POST", "PUT", "DELETE") and not (h.headers.get("X-Betreiber") or "").strip():
		return h.fehler(400, "betreiber_fehlt", "Kopf X-Betreiber (angemeldete Person des Backoffice) fehlt")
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
			g = gruppen.setdefault(x["gruppe"], {"nr": x["gruppe"], "titel": x["angaben"]["titel"], "art": x["art"], "seite": x["seite"], "anzahl": 0, "traeger": 0, "dringend": False})
			g["anzahl"] += 1
			g["dringend"] = g["dringend"] or x["dringend"]
			g["traeger"] = len({y["kundennummer"] for y in eintraege if y["gruppe"] == x["gruppe"]})
		return h.antwort(200, {"eintraege": eintraege, "gruppen": list(gruppen.values())})
	if len(t) == 4 and t[:2] == ["ki", "rueckmeldungen"] and methode == "POST" and t[3] in ("bearbeiten", "loeschen"):
		x = next((x for x in zustand["rueckmeldungen"] if x["id"] == t[2]), None)
		if not x:
			return h.fehler(404, "nicht_gefunden", "Rückmeldung unbekannt")
		if not isinstance(d.get("version"), int) or d["version"] != x["version"]:
			return h.fehler(409, "stand_veraltet", "Die Rückmeldung wurde inzwischen geändert")
		if t[3] == "loeschen":
			zustand["rueckmeldungen"].remove(x)
			return h.antwort(200, {"geloescht": True})
		ziel = d.get("zustand") or x["zustand"]
		if ziel != x["zustand"] and ziel not in RUECK_NACH[x["zustand"]] or x["zustand"] == "ZURUECKGEZOGEN":
			return h.fehler(409, "falscher_zustand", "Dieser Wechsel des Zustands ist nicht möglich")
		grund = d.get("ablehnungsgrund") or x["ablehnungsgrund"] if ziel == "ABGELEHNT" else None
		if ziel == "ABGELEHNT" and grund not in ABLEHNUNG:
			return h.fehler(422, "ungueltig", "Grund der Ablehnung fehlt")
		if d.get("prioritaet") is not None and d["prioritaet"] not in (1, 2, 3):
			return h.fehler(422, "ungueltig", "Priorität 1 bis 3")
		if d.get("was_ist_neu") and ziel != "ERLEDIGT":
			return h.fehler(422, "ungueltig", "Ein Eintrag in „Was ist neu?“ gehört nur zu einer erledigten Rückmeldung")
		if d.get("modul") is not None and not MODUL.match(d["modul"]) or d.get("groesse") not in (None, *GROESSEN):
			return h.fehler(422, "ungueltig", "Bereich oder Umfang ungültig")
		x.update({"zustand": ziel, "prioritaet": d.get("prioritaet"), "ablehnungsgrund": grund, "modul": d.get("modul"), "groesse": d.get("groesse"),
		          "was_ist_neu": d.get("was_ist_neu") if ziel == "ERLEDIGT" else None, "version": x["version"] + 1})
		return h.antwort(200, x)
	if t == ["ki", "rueckmeldungen", "paket"] and methode == "POST":
		# Wie das Produkt: Auftrag als Markdown zum Herunterladen; zurückgezogene ohne Text entfallen
		if not isinstance(d.get("ids"), list) or not 1 <= len(d["ids"]) <= 200:
			return h.fehler(422, "ungueltig", "1 bis 200 Rückmeldungen")
		auswahl = [x for x in zustand["rueckmeldungen"] if x["id"] in set(d["ids"]) and x["angaben"].get("titel")]
		if not auswahl:
			return h.fehler(404, "nicht_gefunden", "Keine Rückmeldung gewählt")
		tag = jetzt.date().isoformat()
		teile = [f"# Rückmeldungen über Smart ({tag})"] + [
			f"## {i}. {x['angaben']['titel']}\n\n- Art: {x['art']}\n- Ziel: {x['angaben'].get('ziel') or '–'}\n- Heute: {x['angaben'].get('heute') or '–'}"
			f"\n- Erwartet: {x['angaben'].get('erwartet') or '–'}\n- Fehlercodes: {', '.join(x['fehlercodes']) or '–'}\n- Werkzeuge: {', '.join(x['werkzeuge']) or '–'}"
			for i, x in enumerate(auswahl, 1)
		]
		return h.antwort(200, {"dateiname": f"rueckmeldungen-{tag}-{len(auswahl)}", "markdown": "\n\n".join(teile) + "\n", "anzahl": len(auswahl)})
	return NotImplemented

