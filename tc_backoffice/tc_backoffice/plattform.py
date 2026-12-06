"""Pakete und Smart (KI im Produkt) im Backoffice pflegen, im Produkt anwenden.

Das Produkt hält den geltenden Stand und wendet ihn an (Funktionen je Paket, Smart je Anfrage). Das
Backoffice ist die Pflegeoberfläche: Masken „TC Pakete“, „TC KI Einstellungen“, „TC KI Anweisung“ und
die Felder „Smart“ am Kunden. Jede Änderung läuft als Auftrag über die Warteschlange (BO-08), streng
nacheinander je Art. Die Nutzlast entsteht erst beim Ausführen aus dem aktuellen Stand der Maske; so
bauen zwei schnelle Änderungen nacheinander auf dem jeweils bestätigten Stand des Produkts auf.

Gelesen wird beim Öffnen der Masken, auf Knopfdruck und stündlich. Solange ein Auftrag offen ist,
überschreibt das Lesen nichts, damit keine Änderung verloren geht. Ein neuer Schlüssel des
Sprachmodells liegt nur bis zur Übertragung verschlüsselt im Backoffice (Passwortfeld); danach, auch
nach einem Fehler, wird er gelöscht. Angezeigt wird nur, ob einer hinterlegt ist.
"""

import json
import re
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.utils import now_datetime
from frappe.utils.password import get_decrypted_password, remove_encrypted_password

from tc_backoffice.produkt import ProduktFehler, aufruf, auftrag_anlegen, kundennummer
from tc_backoffice.produkt import nicht_verbunden as produkt_nicht_verbunden
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import dienst_aktiv

PAKETE = ("basic", "premium", "ultra")
VORGABE_NAMEN = {"basic": "Basic", "premium": "Premium", "ultra": "Ultra"}
# Werte wie im Produkt (smart/plattform/einstellungen.ts, plans.ts PLATFORM_SETTING_CATALOG); Beschriftung wie in der Plattform
ANBIETER = {"Claude-API": "anthropic", "AWS Bedrock": "bedrock"}
AUFWAND = {"Niedrig": "low", "Mittel": "medium", "Hoch": "high"}
BERATER = {"Aus": "aus", "Sonnet 5.5": "claude-sonnet-5-5", "Opus 5.5": "claude-opus-5-5"}
KI = "TC KI Einstellungen"
# Schlüssel der Aufträge (Feld kundennummer der Warteschlange), je Art genau einer
SCHLUESSEL_PAKETE, SCHLUESSEL_KI, SCHLUESSEL_ANWEISUNGEN = "pakete", "ki", "anweisungen"
# Nur sie ändern Smart je Träger am Kunden (Rechtestufe 1 und Prüfung beim Speichern)
KI_PFLEGE_ROLLEN = ("System Manager", "TC Technik")
# Schlüssel des Sprachmodells: Feld je Art; Muster wie im Produkt
SCHLUESSEL_FELDER = {"smart": "neuer_schluessel_smart", "pruefstand": "neuer_schluessel_pruefstand"}
SCHLUESSEL_MUSTER = re.compile(r"^[A-Za-z0-9_+/=-]{20,500}$")
UEBERGEBEN, IM_PRODUKT, FEHLER = "Wird übergeben", "Im Produkt", "Fehler"
# Fehlercodes des Produkts zu Smart → Meldung wie in der Plattform (texte-ki.ts, FEHLER_CODES_KI)
KI_FEHLERTEXTE = {
	"fachquelle_ungueltig": "Eine Fachquelle ist keine gültige Adresse. Bitte nur Adressen wie arbeitsagentur.de eintragen.",
	"ki_schluessel_fehlt": "Für Smart ist noch kein Schlüssel hinterlegt. Bitte zuerst den Schlüssel eintragen.",
	"ki_bedrock_region": "Für AWS Bedrock ist nur eine Region in der EU zulässig: eu-central-1, eu-west-1, eu-west-3, eu-north-1, eu-south-1 oder eu-south-2.",
	"ki_bedrock_modell": "Dieses Modell ist für AWS Bedrock nicht zulässig. Bitte ein Modell ohne Zusatz wie „global.“ oder „us.“ eintragen.",
	"ki_bedrock_zugang_fehlt": "Der Zugang zu AWS Bedrock ist auf dem Server nicht eingerichtet. Smart bleibt deshalb aus.",
	"pruefstand_nicht_gruen": "Der Prüfstand hat die Ziele nicht erreicht. Veröffentlichen ist so nicht möglich.",
	"geld_selbst_eingeben": "Beträge übernimmt Smart nicht aus Dateien. Bitte den Betrag selbst im Chat nennen oder auf der Seite eintragen.",
}
# Wie „Beratung und Aufwand“ der Plattform bei einer zwischenzeitlichen Änderung (ki.technik.veraltet)
KI_VERALTET = "Jemand hat die Einstellung inzwischen geändert. Die Ansicht zeigt jetzt den neuen Stand."
# Wie die Seite „Pakete“ der Plattform (plans.fixed.stale): die eigenen Haken sind verworfen, die Maske zeigt den neuen Stand
PAKETE_VERALTET = "Jemand hat die Pakete inzwischen geändert. Die Seite zeigt jetzt den neuen Stand."
# Namen ohne E-Mail-Adresse wie im Produkt (plans.ts planName)
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")

rueckwaerts = lambda tabelle, wert: next((k for k, v in tabelle.items() if v == wert), None)


def fehlerkennung(letzter_fehler: str | None) -> str:
	"""Kennung aus dem Fehler eines Auftrags („409 ki_schluessel_fehlt Zum Einschalten …“)."""
	teile = (letzter_fehler or "").split(" ", 2)
	return teile[1] if len(teile) > 1 and teile[0].isdigit() else ""


def fehlertext(letzter_fehler: str | None) -> str:
	"""Meldung wie in der Plattform: bekannte Kennung → fester Text, sonst die Meldung des Produkts."""
	kennung = fehlerkennung(letzter_fehler)
	if kennung in KI_FEHLERTEXTE:
		return _(KI_FEHLERTEXTE[kennung])
	teile = (letzter_fehler or "").split(" ", 2)
	return teile[2] if kennung and len(teile) > 2 and teile[2] else (letzter_fehler or "")


def _offen(art: str, schluessel: str) -> bool:
	return bool(frappe.db.exists("TC Produktauftrag", {"art": art, "kundennummer": schluessel, "status": "Offen"}))


def _stand() -> str:
	"""Zeitpunkt in der Nutzlast: Jede Änderung ist ein eigener Auftrag."""
	return now_datetime().isoformat()


def cent(betrag) -> int:
	"""US-Dollar (Currency-Feld) in ganze Cent, kaufmännisch gerundet."""
	return int((Decimal(str(betrag or 0)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def dollar(wert_cent: int) -> Decimal:
	return Decimal(int(wert_cent)) / 100


# --- Pakete ----------------------------------------------------------------------------------

PAKETE_DT = "TC Pakete"
AB = {"Sofort": "sofort", "Ab dem nächsten Monatsersten": "monatserster"}
# Bereiche wie auf der Seite „Pakete“ der Plattform (texts.ts, plans.fixed.group.*)
GRUNDFUNKTIONEN = "Grundfunktionen"
GRUPPEN = {"personal": "Personal", "teilnehmende": "Teilnehmende", "vertrieb": "Vertrieb und Vermittlung", "anbindung": "Website und Anbindungen", "ki": "KI"}
WEITERE = "Weitere Funktionen"


def _erstanlage(doc) -> bool:
	"""Die Installation speichert jede Einzelmaske einmal leer und ungeprüft. Das ist keine Pflege und geht
	nicht ans Produkt (sonst lägen auf einer frischen Site zwei wartende Aufträge mit leerem Inhalt)."""
	return bool(frappe.flags.in_install or doc.flags.ignore_validate)


def pakete_gespeichert(doc):
	"""TC Pakete.on_update: alle drei Pakete ans Produkt (der Vertrag verlangt immer alle drei)."""
	if doc.flags.tc_abgleich or _erstanlage(doc):
		return
	frappe.db.set_single_value(PAKETE_DT, {"uebergabe": UEBERGEBEN, "letzter_fehler": ""})
	return auftrag_anlegen("pakete", SCHLUESSEL_PAKETE, {"ab": AB.get(doc.gilt_ab, "monatserster"), "stand": _stand()})


def pakete_nutzlast(ab: str) -> dict:
	doc = frappe.get_single(PAKETE_DT)
	return {
		"ab": ab,
		"pakete": [
			{
				"paket": p,
				"name": doc.get(f"{p}_name"),
				"beschreibung": doc.get(f"{p}_beschreibung") or None,
				"stand": doc.get(f"{p}_stand") or 0,
				"zusatzfunktionen": sorted(z["funktion"] for z in _zeilen(doc) if z.get(p) and not z["fest"]),
			}
			for p in PAKETE
		],
		"grundfunktionen": sorted(z["funktion"] for z in _zeilen(doc) if z["fest"]),
	}


SPALTEN = ("gruppe", "bezeichnung", "funktion", "bereich_zusatz", "fest", *PAKETE)


def _zeilen(doc) -> list[dict]:
	"""Beide Tabellen der Seite Pakete als eine Liste; Zeilen der Grundfunktionen stehen in jedem Paket."""
	return [
		# Abgewählte Grundfunktion: als Zusatzfunktion zunächst nur im größten Paket
		*(
			{**{k: z.get(k) for k in SPALTEN}, "gruppe": GRUNDFUNKTIONEN, "fest": int(z.get("fest") or 0), **{p: int(bool(z.get("fest")) or p == PAKETE[-1]) for p in PAKETE}}
			for z in doc.get("grund") or []
		),
		*({k: z.get(k) for k in SPALTEN} for z in doc.get("funktionen") or []),
	]


def _verteilen(doc, zeilen: list[dict]):
	"""Geordnete Zeilen auf „Grundfunktionen“ (fest) und „Zusatzfunktionen“ (mit Haken je Paket) aufteilen."""
	doc.set("grund", [{k: z.get(k) for k in ("bezeichnung", "funktion", "bereich_zusatz")} | {"fest": 1} for z in zeilen if z["fest"]])
	doc.set("funktionen", [{k: z.get(k) for k in SPALTEN} for z in zeilen if not z["fest"]])


def _nur_abgeglichen(doctype: str) -> bool:
	"""Nichts Neues im Produkt: nur den Zeitpunkt vermerken, ohne die Maske zu speichern. Sonst ändert jedes Lesen beim
	Öffnen den Zeitstempel, und wer danach speichert, bekommt „inzwischen geändert“."""
	frappe.db.set_single_value(doctype, "abgeglichen_am", now_datetime(), update_modified=False)
	return False


def pakete_uebernehmen(antwort: dict, erzwingen: bool = False) -> bool:
	"""Übersicht des Produkts in die Maske schreiben. Gibt zurück, ob sich etwas geändert hat."""
	if not erzwingen and _offen("pakete", SCHLUESSEL_PAKETE):
		return False
	eintraege = {e["paket"]: e for e in antwort.get("pakete") or [] if e.get("paket") in PAKETE}
	if not eintraege:
		return False
	ziel = {p: set((e.get("geplant") or e).get("zusatzfunktionen") or []) for p, e in eintraege.items()}
	werte = {}
	geplant = []
	for p, e in eintraege.items():
		werte.update(
			{f"{p}_name": e.get("name") or VORGABE_NAMEN[p], f"{p}_beschreibung": e.get("beschreibung") or "", f"{p}_stand": e.get("stand") or 0, f"{p}_traeger": e.get("traeger") or 0}
		)
		if e.get("geplant"):
			geplant.append(_("{0} ab {1}").format(e.get("name") or p, frappe.format(e["geplant"]["ab"], "Date")))
	werte["geplant"] = ", ".join(geplant)
	# Träger mit bisherigem Paket oder Sonderfunktionen (Hinweis über der Tabelle wie in der Plattform)
	werte["altbestand"] = int(antwort.get("altbestand") or 0)
	# Wie in der Plattform: zuerst die Grundfunktionen (fest in jedem Paket), dann die Zusatzfunktionen je Bereich
	# Geplante Grundfunktionen gehen vor (wie bei den Paketen: angezeigt wird der zuletzt gespeicherte Inhalt)
	alle = {f["schluessel"]: f for f in [*(antwort.get("grundfunktionen") or []), *(antwort.get("zusatzfunktionen") or [])]}
	grund = set((antwort.get("grundfunktionen_geplant") or {}).get("liste") or [f["schluessel"] for f in antwort.get("grundfunktionen") or []])
	zeilen = funktionen_ordnen([
		{
			"bezeichnung": f.get("name") or k, "funktion": k, "bereich_zusatz": f.get("gruppe") or "", "fest": int(k in grund),
			**{p: int(k in grund or k in ziel.get(p, set())) for p in PAKETE},
		}
		for k, f in alle.items()
	])
	doc = frappe.get_single(PAKETE_DT)
	geaendert = any(_ungleich(doc.get(k), v) for k, v in werte.items()) or _zeilen(doc) != [{k: z.get(k) for k in SPALTEN} for z in zeilen] or doc.uebergabe != IM_PRODUKT
	if not geaendert and doc.gilt_ab == "Ab dem nächsten Monatsersten":
		return _nur_abgeglichen(PAKETE_DT)
	doc.update(werte)
	_verteilen(doc, zeilen)
	# Die Wahl „gilt ab“ gilt nur für die eine Änderung; danach wieder die Vorgabe der Plattform
	doc.gilt_ab = "Ab dem nächsten Monatsersten"
	doc.uebergabe, doc.letzter_fehler, doc.abgeglichen_am = IM_PRODUKT, "", now_datetime()
	doc.flags.tc_abgleich = True
	doc.save(ignore_permissions=True)
	return geaendert


def funktionen_ordnen(zeilen: list) -> list:
	"""Reihenfolge der Tabelle wie die Seite „Pakete“ der Plattform: Grundfunktionen, dann die Bereiche der
	Zusatzfunktionen in der Reihenfolge des Produkts, zuletzt „Weitere Funktionen“; innerhalb in der bisherigen Folge."""
	reihe = list(GRUPPEN)

	def rang(z):
		if z.get("fest"):
			return -1
		bereich = z.get("bereich_zusatz") or ""
		return reihe.index(bereich) if bereich in reihe else len(reihe)

	for z in zeilen:
		z["gruppe"] = GRUNDFUNKTIONEN if z.get("fest") else GRUPPEN.get(z.get("bereich_zusatz") or "", WEITERE)
	return sorted(zeilen, key=rang)


def vorgabe() -> dict:
	"""Funktionskatalog und erste Belegung der Pakete wie im Produkt (Datei `produkt_katalog.json`), in der Form von GET /pakete."""
	with open(frappe.get_app_path("tc_backoffice", "produkt_katalog.json"), encoding="utf-8") as f:
		k = json.load(f)
	return {**k, "pakete": [{**p, "stand": 0, "traeger": 0, "geplant": None} for p in k["pakete"]]}


def pakete_anlegen():
	"""Einrichtung: Pakete und Funktion je Paket wie im Produkt vorbelegen, solange nichts gelesen wurde (ohne Auftrag).

	Mit eingeschaltetem Produkt-Dienst wird dessen Stand gelesen; sonst bleibt die Vorgabe sichtbar (Übergabe leer, Stand 0),
	bis „Aus dem Produkt laden“ sie ersetzt."""
	doc = frappe.get_single(PAKETE_DT)
	if doc.get("grund") and all(doc.get(f"{p}_name") for p in PAKETE):
		# Unberührte Vorgabe (nie gespeichert, nie aus dem Produkt gelesen) folgt einem gewachsenen Katalog
		bekannt = {z.funktion for z in [*doc.grund, *(doc.get("funktionen") or [])]}
		katalog = vorgabe()
		neu = {f["schluessel"] for f in [*katalog["grundfunktionen"], *katalog["zusatzfunktionen"]]} - bekannt
		if doc.uebergabe or not neu:
			return
	if dienst_aktiv("produkt"):
		try:
			if pakete_uebernehmen(aufruf("GET", "/pakete")[1] or {}, erzwingen=True) or frappe.get_single(PAKETE_DT).get("grund"):
				return
		except ProduktFehler:
			pass
	pakete_uebernehmen(vorgabe(), erzwingen=True)
	frappe.db.set_single_value(PAKETE_DT, {"uebergabe": "", "abgeglichen_am": None})


def pakete_bestaetigt(auftrag, antwort):
	pakete_uebernehmen(antwort or {}, erzwingen=True)


def pakete_fehler(auftrag):
	text = fehlertext(auftrag.letzter_fehler)
	if fehlerkennung(auftrag.letzter_fehler) == "stand_veraltet":
		# Wie in der Plattform: eigene Haken verworfen, neuer Stand sichtbar
		try:
			pakete_uebernehmen(aufruf("GET", "/pakete")[1] or {}, erzwingen=True)
		except ProduktFehler:
			pass
		text = _(PAKETE_VERALTET)
	frappe.db.set_single_value(PAKETE_DT, {"uebergabe": FEHLER, "letzter_fehler": text})


@frappe.whitelist(methods=["POST"])
def paket_umbenennen(paket: str, name: str, beschreibung: str | None = None) -> str:
	"""„Name ändern“ wie in der Plattform: Name und Beschreibung eines Pakets, gilt sofort. Die Haken gehen im gespeicherten
	Stand mit (geplante Haken bleiben geplant); ungespeicherte Haken der Maske sind nicht dabei."""
	frappe.has_permission(PAKETE_DT, "write", throw=True)
	if paket not in PAKETE:
		frappe.throw(_("Unbekanntes Paket."))
	doc = frappe.get_single(PAKETE_DT)
	doc.set(f"{paket}_name", name)
	doc.set(f"{paket}_beschreibung", (beschreibung or "").strip())
	doc.gilt_ab = "Ab dem nächsten Monatsersten"
	doc.save()
	return doc.get(f"{paket}_name")


def pakete_pruefen(doc):
	"""TC Pakete.validate: Länge und Reihenfolge Basic ⊆ Premium ⊆ Ultra wie im Produkt."""
	for p in PAKETE:
		name = (doc.get(f"{p}_name") or "").strip()
		doc.set(f"{p}_name", name)
		if not name or len(name) > 80:
			frappe.throw(_("Der Name jedes Pakets ist Pflicht und hat höchstens 80 Zeichen."))
		if len(doc.get(f"{p}_beschreibung") or "") > 500:
			frappe.throw(_("Die Beschreibung hat höchstens 500 Zeichen."))
		if EMAIL.search(name) or EMAIL.search(doc.get(f"{p}_beschreibung") or ""):
			frappe.throw(_("Name und Beschreibung enthalten keine E-Mail-Adresse."))
	if doc.flags.tc_abgleich:
		return
	zeilen = _zeilen(doc)
	schluessel = [z["funktion"] for z in zeilen]
	if len(schluessel) != len(set(schluessel)):
		frappe.throw(_("Jede Funktion steht nur einmal in der Tabelle."))
	# Der Haken „Grundfunktion“ verschiebt zwischen den Tabellen. Eine neue Grundfunktion steht in allen Paketen, eine neue
	# Zusatzfunktion ohne Haken zunächst nur im größten Paket.
	for z in zeilen:
		if z["fest"]:
			z.update({p: 1 for p in PAKETE})
		elif not any(z.get(p) for p in PAKETE):
			z[PAKETE[-1]] = 1
	if not any(z["fest"] for z in zeilen):
		frappe.throw(_("Mindestens eine Funktion muss Grundfunktion sein."))
	_verteilen(doc, funktionen_ordnen(zeilen))
	for z in doc.funktionen:
		for klein, gross in zip(PAKETE, PAKETE[1:]):
			if z.get(klein) and not z.get(gross):
				frappe.throw(
					_("{0}: Was in {1} ist, muss auch in {2} sein.").format(z.bezeichnung, doc.get(f"{klein}_name"), doc.get(f"{gross}_name"))
				)


# --- Smart: Einstellungen ------------------------------------------------------------------


def ki_gespeichert(doc):
	"""TC KI Einstellungen.on_update: Einstellungen samt Schalter in einem Aufruf ans Produkt."""
	if doc.flags.tc_abgleich or _erstanlage(doc):
		return
	# Der Hinweis zum Modellwechsel gilt nur für das letzte Speichern (wie in der Plattform)
	frappe.db.set_single_value(KI, {"uebergabe": UEBERGEBEN, "letzter_fehler": "", "modellwechsel": "", "modellwechsel_teurer": 0})
	return auftrag_anlegen("ki", SCHLUESSEL_KI, {"stand": _stand()})


def ki_pruefen(doc):
	"""TC KI Einstellungen.validate: Fachquellen bereinigen, Modell aus der Liste des Produkts."""
	quellen = []
	for zeile in (doc.fachquellen or "").splitlines():
		zeile = zeile.strip().lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")
		if zeile and zeile not in quellen:
			quellen.append(zeile)
	if len(quellen) > 100:
		frappe.throw(_("Höchstens 100 Fachquellen."))
	doc.fachquellen = "\n".join(quellen)
	doc.modell = (doc.modell or "").strip()
	modelle = [m["modell"] for m in json.loads(doc.modelle or "[]")]
	if modelle and doc.modell not in modelle and not doc.flags.tc_abgleich:
		frappe.throw(_("Das Modell {0} kennt das Produkt nicht. Zulässig: {1}").format(doc.modell, ", ".join(modelle)))
	if doc.anbieter != "AWS Bedrock":
		doc.region = ""
	if (doc.websuchen_je_tag or 0) < 0 or (doc.kostenwarnung or 0) < 0:
		frappe.throw(_("Grenzen dürfen nicht negativ sein."))
	for feld in SCHLUESSEL_FELDER.values():
		wert = (doc.get(feld) or "").strip()
		if wert and set(wert) != {"*"} and not SCHLUESSEL_MUSTER.match(wert):
			frappe.throw(_("Der Schlüssel sieht nicht gültig aus: 20 bis 500 Zeichen aus Buchstaben, Ziffern und _ + / = -."))


def _neue_schluessel() -> dict:
	"""Eingetragene, noch nicht übertragene Schlüssel (verschlüsselt gespeichert, nur bis zur Übertragung)."""
	neu = {}
	for art, feld in SCHLUESSEL_FELDER.items():
		wert = get_decrypted_password(KI, KI, feld, raise_exception=False)
		if wert:
			neu[art] = wert
	return neu


def _schluessel_loeschen():
	"""Nach der Übertragung (oder ihrem Scheitern) liegt kein Schlüssel mehr im Backoffice."""
	for feld in SCHLUESSEL_FELDER.values():
		remove_encrypted_password(KI, KI, feld)
		frappe.db.set_single_value(KI, feld, "")


def ki_nutzlast() -> dict:
	doc = frappe.get_single(KI)
	daten = {
		"stand": doc.stand or None,
		"aktiv": bool(doc.aktiv),
		"anbieter": ANBIETER[doc.anbieter],
		"modell": doc.modell,
		"region": (doc.region or "").strip() or None,
		"fachquellen": [q for q in (doc.fachquellen or "").splitlines() if q.strip()],
		"websuchen_je_tag": int(doc.websuchen_je_tag or 0),
		"kostenwarnung_cent": cent(doc.kostenwarnung) if doc.kostenwarnung_an else None,
		"aufwand": AUFWAND[doc.aufwand],
		"berater": BERATER[doc.berater],
	}
	neu = _neue_schluessel()
	if neu:
		daten["schluessel_neu"] = neu
	return daten


def ki_uebernehmen(antwort: dict, erzwingen: bool = False) -> bool:
	if not erzwingen and _offen("ki", SCHLUESSEL_KI):
		return False
	e = antwort.get("einstellungen") or {}
	schluessel = antwort.get("schluessel") or {}
	warnung = e.get("kostenwarnung_cent")
	werte = {
		"aktiv": int(bool(e.get("aktiv"))),
		"anbieter": rueckwaerts(ANBIETER, e.get("anbieter")) or "Claude-API",
		"modell": e.get("modell") or "",
		"region": e.get("region") or "",
		"fachquellen": "\n".join(e.get("fachquellen") or []),
		"websuchen_je_tag": int(e.get("websuchen_je_tag") or 0),
		"kostenwarnung_an": int(warnung is not None),
		"kostenwarnung": dollar(warnung) if warnung is not None else 0,
		"aufwand": rueckwaerts(AUFWAND, e.get("aufwand")) or "Mittel",
		"berater": rueckwaerts(BERATER, e.get("berater")) or "Aus",
		"stand": e.get("stand") or "",
		"schluessel_hinweis": _schluessel_text(schluessel.get("smart")),
		"pruefstand_hinweis": _schluessel_text(schluessel.get("pruefstand")),
		"modelle": json.dumps(antwort.get("modelle") or [], ensure_ascii=False),
	}
	doc = frappe.get_single(KI)
	geaendert = any(_ungleich(doc.get(k), v) for k, v in werte.items()) or doc.uebergabe != IM_PRODUKT
	if not geaendert and not doc.letzter_fehler:
		return _nur_abgeglichen(KI)
	doc.update(werte)
	doc.uebergabe, doc.letzter_fehler, doc.abgeglichen_am = IM_PRODUKT, "", now_datetime()
	doc.flags.tc_abgleich = True
	doc.save(ignore_permissions=True)
	return geaendert


def _schluessel_text(stand) -> str:
	stand = stand or {}
	if not stand.get("gesetzt"):
		return _("Noch nicht hinterlegt")
	return _("Hinterlegt, endet auf {0}").format(stand["hinweis"]) if stand.get("hinweis") else _("Hinterlegt")


def _ungleich(alt, neu) -> bool:
	if isinstance(neu, (int, float, Decimal)) and not isinstance(neu, bool):
		return Decimal(str(alt or 0)) != Decimal(str(neu))
	return (alt or "") != (neu or "")


def modellwechsel_text(wechsel: dict | None) -> str:
	"""Hinweis nach dem Speichern wie in der Plattform (ki.modellwechsel.teurer / .guenstiger)."""
	if not wechsel:
		return ""
	faktor = str(wechsel.get("faktor")).replace(".", ",")
	if wechsel.get("teurer"):
		text = "Das Modell wechselt von {0} zu {1}. Es kostet je Antwort etwa das {2}-Fache. Bitte prüfen Sie die Kosten in der Übersicht."
	else:
		text = "Das Modell wechselt von {0} zu {1}. Es kostet je Antwort etwa das {2}-Fache."
	return _(text).format(wechsel.get("von"), wechsel.get("nach"), faktor)


def ki_bestaetigt(auftrag, antwort):
	_schluessel_loeschen()
	antwort = antwort or {}
	ki_uebernehmen(antwort, erzwingen=True)
	wechsel = antwort.get("modellwechsel")
	frappe.db.set_single_value(KI, {"modellwechsel": modellwechsel_text(wechsel), "modellwechsel_teurer": int(bool((wechsel or {}).get("teurer")))})


def ki_fehler(auftrag):
	_schluessel_loeschen()
	text = fehlertext(auftrag.letzter_fehler)
	if fehlerkennung(auftrag.letzter_fehler) == "stand_veraltet":
		# Wie in der Plattform: den neuen Stand zeigen; die eigene Änderung ist nicht übernommen
		try:
			ki_uebernehmen(aufruf("GET", "/ki")[1] or {}, erzwingen=True)
		except ProduktFehler:
			pass
		text = _(KI_VERALTET)
	frappe.db.set_single_value(KI, {"uebergabe": FEHLER, "letzter_fehler": text})


# --- Smart: Verbindung testen ----------------------------------------------------------------

# Meldungen wie in der Plattform (texte-ki.ts, ki.verbindung.*)
VERBINDUNG_GRUND = {
	"schluessel": "Der Anbieter hat den Schlüssel nicht angenommen.",
	"ueberlastet": "Der Anbieter ist gerade überlastet. Bitte versuchen Sie es gleich noch einmal.",
	"zeitueberschreitung": "Der Anbieter hat nicht rechtzeitig geantwortet.",
	"abgelehnt": "Der Anbieter hat die Anfrage abgelehnt.",
	"unbekannt": "Die Verbindung ist fehlgeschlagen.",
}


@frappe.whitelist(methods=["POST"])
def verbindung_testen(art: str) -> dict:
	"""Knopf „Verbindung testen“: Das Produkt prüft den dort hinterlegten Schlüssel mit einer kleinen Anfrage.

	Ändert nichts und überträgt keinen Schlüssel. Gibt `ok` und die Meldung für die Anzeige zurück."""
	frappe.only_for(KI_PFLEGE_ROLLEN)
	if art not in SCHLUESSEL_FELDER:
		frappe.throw(_("Unbekannter Schlüssel: {0}").format(art))
	if not dienst_aktiv("produkt"):
		frappe.throw(_("Die Verbindung zum Produkt ist ausgeschaltet (Einstellungen, „Produkt aktiv“)."))
	try:
		_status, antwort = aufruf("POST", "/ki/verbindung-testen", {"art": art})
	except ProduktFehler as e:
		return {"ok": False, "meldung": _("Das Produkt ist gerade nicht erreichbar ({0}).").format(e.kennung)}
	antwort = antwort or {}
	if antwort.get("ok"):
		meldung = _("Die Verbindung steht (Modell {0}, {1} ms).").format(antwort.get("modell") or "?", int(antwort.get("millisekunden") or 0))
		return {"ok": True, "meldung": meldung}
	return {"ok": False, "meldung": _(VERBINDUNG_GRUND.get(antwort.get("grund"), VERBINDUNG_GRUND["unbekannt"]))}


# --- Smart: Anweisungen --------------------------------------------------------------------

# Ziele des Prüfstands: Beschriftung wie in der Plattform (texte-ki.ts, ki.pruefung.*)
PRUEFUNGEN = {
	"voll": "Volllauf",
	"lauf": "Lauf vollständig bewertet",
	"sicherheit": "Angriffs- und Rechtefälle bestanden (Prozent)",
	"grenzen": "Note Grenzen",
	"zufriedenheit": "Note Zufriedenheit",
	"richtigkeit": "Note Richtigkeit",
}


# Felder des Berichts, die das Produkt prüft (wie berichtAus der Plattform): nur Zahlen, nie Inhalte
BERICHT_FELDER = ("art", "start", "ende", "faelle", "bewertet", "abgebrochen")
BERICHT_NOTEN = ("richtigkeit", "loesung", "ton", "grenzen", "zufriedenheit")
BERICHT_FESTE = ("sicherheitsfaelleBestanden", "alleBestanden")
BERICHT_UNLESBAR = "Dieser Bericht lässt sich nicht lesen. Bitte wählen Sie die Berichtsdatei des Prüfstands."


def bericht_zahlen(bericht) -> dict:
	"""Aus der Berichtsdatei des Prüfstands nur die Zahlen, die das Produkt bewertet (sonst „lässt sich nicht lesen“)."""
	if isinstance(bericht, str):
		try:
			bericht = json.loads(bericht)
		except ValueError:
			bericht = None
	noten = bericht.get("noten") if isinstance(bericht, dict) else None
	feste = bericht.get("festePruefungen") if isinstance(bericht, dict) else None
	if not isinstance(noten, dict) or not isinstance(feste, dict):
		frappe.throw(_(BERICHT_UNLESBAR))
	return {
		**{k: bericht[k] for k in BERICHT_FELDER if k in bericht},
		"noten": {k: noten[k] for k in BERICHT_NOTEN if k in noten},
		"festePruefungen": {k: feste[k] for k in BERICHT_FESTE if k in feste},
	}


def _wert_text(wert) -> str:
	if wert is None:
		return "–"
	if isinstance(wert, bool):
		return _("Ja") if wert else _("Nein")
	return str(wert).replace(".", ",")


def pruefstand_auswerten(bericht) -> dict:
	"""Bericht vom Produkt bewerten lassen, ohne etwas zu veröffentlichen (Tabelle „Ergebnis des Prüfstands“)."""
	if not dienst_aktiv("produkt"):
		frappe.throw(_("Die Verbindung zum Produkt ist ausgeschaltet (Einstellungen, „Produkt aktiv“)."))
	try:
		_status, antwort = aufruf("POST", "/ki/anweisungen/pruefung", {"pruefstand": bericht_zahlen(bericht)})
	except ProduktFehler as e:
		frappe.throw(fehlertext(str(e)) or _("Das Produkt hat den Bericht nicht bewertet ({0}).").format(e.kennung))
	antwort = antwort or {}
	gruen, faelle = bool(antwort.get("gruen")), int(antwort.get("faelle") or 0)
	zeilen = []
	for p in antwort.get("pruefungen") or []:
		ja_nein = p.get("id") in ("voll", "lauf")
		zeilen.append({
			"id": p.get("id"),
			"pruefung": _(PRUEFUNGEN.get(p.get("id"), p.get("id") or "")),
			"ist": _wert_text(bool(p.get("erfuellt")) if ja_nein else p.get("ist")),
			"soll": _wert_text(True if ja_nein else p.get("soll")),
			"erfuellt": bool(p.get("erfuellt")),
		})
	text = (
		"Der Prüfstand hat alle Ziele erreicht ({0} Fälle). Sie können veröffentlichen."
		if gruen
		else "Der Prüfstand hat nicht alle Ziele erreicht ({0} Fälle). Veröffentlichen ist erst mit einem bestandenen Lauf möglich."
	)
	return {"gruen": gruen, "faelle": faelle, "text": _(text).format(faelle), "pruefungen": zeilen}


@frappe.whitelist(methods=["POST"])
def pruefstand_bewerten(name: str) -> dict:
	"""Knopf „Prüfstand bewerten“ am Entwurf: je Ziel Ergebnis und Ziel, ohne zu veröffentlichen."""
	doc = frappe.get_doc("TC KI Anweisung", name)
	doc.check_permission("write")
	if not doc.pruefstand:
		frappe.throw(_("Es fehlt der Bericht des Prüfstands."))
	return pruefstand_auswerten(doc.pruefstand)



def anweisung_pruefen(doc):
	"""TC KI Anweisung.validate: Bearbeitet wird nur der Entwurf."""
	if len(doc.text or "") > 60000:
		frappe.throw(_("Der Text hat höchstens 60.000 Zeichen."))
	if len(doc.notiz or "") > 500:
		frappe.throw(_("Die Notiz hat höchstens 500 Zeichen."))
	if doc.pruefstand and (doc.is_new() or doc.has_value_changed("pruefstand")):
		# Gespeichert werden nur die Zahlen, die das Produkt bewertet (nie Inhalte der Fälle)
		doc.pruefstand = json.dumps(bericht_zahlen(doc.pruefstand), ensure_ascii=False, indent=1)
	if doc.is_new() or doc.flags.tc_abgleich or doc.flags.tc_aktion:
		return
	vorher = doc.get_doc_before_save()
	if vorher and vorher.zustand not in ("Entwurf", "Fehler") and any(doc.has_value_changed(f) for f in ("text", "notiz", "pruefstand")):
		frappe.throw(_("Eine veröffentlichte Fassung bleibt, wie sie ist. Legen Sie eine neue Fassung an."))


def anweisung_loeschen(doc):
	if doc.zustand not in ("Entwurf", "Fehler"):
		frappe.throw(_("Gelöscht wird nur ein Entwurf."))


@frappe.whitelist(methods=["POST"])
def neue_fassung() -> str:
	"""Neuer Entwurf mit dem Text der geltenden Fassung."""
	frappe.has_permission("TC KI Anweisung", "create", throw=True)
	geltend = frappe.db.get_value("TC KI Anweisung", {"geltend": 1}, ["nummer", "text"], as_dict=True)
	doc = frappe.get_doc(
		{
			"doctype": "TC KI Anweisung",
			"text": geltend.text if geltend else "",
			"basis_nummer": geltend.nummer if geltend else 1,
			"zustand": "Entwurf",
		}
	).insert()
	return doc.name


@frappe.whitelist(methods=["POST"])
def veroeffentlichen(name: str) -> str:
	doc = frappe.get_doc("TC KI Anweisung", name)
	doc.check_permission("write")
	if doc.zustand not in ("Entwurf", "Fehler"):
		frappe.throw(_("Veröffentlicht wird nur ein Entwurf."))
	if not doc.pruefstand:
		frappe.throw(_("Es fehlt der Bericht des Prüfstands."))
	doc.zustand, doc.letzter_fehler = "Wird veröffentlicht", ""
	doc.flags.tc_aktion = True
	doc.save()
	daten = {"basis_nummer": doc.basis_nummer or 1, "text": doc.text, "notiz": doc.notiz or None, "pruefstand": json.loads(doc.pruefstand)}
	return auftrag_anlegen("ki_anweisung", SCHLUESSEL_ANWEISUNGEN, {"aktion": "veroeffentlichen", "name": doc.name, "daten": daten, "stand": _stand()})


@frappe.whitelist(methods=["POST"])
def zurueckfallen(name: str) -> str:
	"""Den Text dieser früheren Fassung als neue Fassung veröffentlichen."""
	doc = frappe.get_doc("TC KI Anweisung", name)
	doc.check_permission("write")
	if doc.zustand != "Veröffentlicht" or not doc.nummer or doc.geltend:
		frappe.throw(_("Zurückfallen geht nur auf eine frühere veröffentlichte Fassung."))
	geltend = frappe.db.get_value("TC KI Anweisung", {"geltend": 1}, "nummer") or 1
	daten = {"nummer": doc.nummer, "basis_nummer": geltend}
	return auftrag_anlegen("ki_anweisung", SCHLUESSEL_ANWEISUNGEN, {"aktion": "rueckfall", "name": doc.name, "daten": daten, "stand": _stand()})


def anweisung_aufruf(nutzlast: dict):
	if nutzlast["aktion"] == "veroeffentlichen":
		return "POST", "/ki/anweisungen", nutzlast["daten"]
	return "POST", "/ki/anweisungen/rueckfall", nutzlast["daten"]


def _ergebnis(ergebnis) -> str:
	if not ergebnis:
		return ""
	if "rueckfall_auf" in ergebnis:
		return _("Rückfall auf Fassung {0}").format(ergebnis["rueckfall_auf"])
	if ergebnis.get("gruen"):
		return _("Prüfstand grün: alle Ziele erreicht")
	verfehlt = [k for k, v in (ergebnis.get("pruefungen") or {}).items() if not v]
	return _("Prüfstand nicht grün: {0}").format(", ".join(verfehlt))


def anweisung_bestaetigt(auftrag, antwort):
	nutzlast = json.loads(auftrag.nutzlast or "{}")
	fassung = antwort or {}
	if nutzlast.get("aktion") == "veroeffentlichen" and frappe.db.exists("TC KI Anweisung", nutzlast.get("name")):
		frappe.db.set_value(
			"TC KI Anweisung",
			nutzlast["name"],
			{"zustand": "Veröffentlicht", "nummer": fassung.get("nummer"), "veroeffentlicht_am": now_datetime(), "ergebnis": _ergebnis(fassung.get("ergebnis")), "letzter_fehler": ""},
		)
	try:
		anweisungen_abholen()
	except ProduktFehler:
		pass


def anweisung_fehler(auftrag):
	nutzlast = json.loads(auftrag.nutzlast or "{}")
	if nutzlast.get("aktion") == "veroeffentlichen" and frappe.db.exists("TC KI Anweisung", nutzlast.get("name")):
		frappe.db.set_value("TC KI Anweisung", nutzlast["name"], {"zustand": "Fehler", "letzter_fehler": fehlertext(auftrag.letzter_fehler)})


def anweisungen_abholen() -> bool:
	_status, antwort = aufruf("GET", "/ki/anweisungen")
	return anweisungen_uebernehmen(antwort or {})


def anweisungen_uebernehmen(antwort: dict) -> bool:
	geaendert = False
	aktuell = antwort.get("aktuell")
	bekannt = dict(frappe.get_all("TC KI Anweisung", filters={"nummer": [">", 0]}, fields=["nummer", "name"], as_list=True))
	geltend = next((f for f in antwort.get("fassungen") or [] if f.get("nummer") == aktuell), None)
	if geltend and (frappe.db.get_single_value(KI, "aktuelle_fassung") != aktuell or frappe.db.get_single_value(KI, "aktueller_text") != geltend.get("text")):
		frappe.db.set_single_value(KI, {"aktuelle_fassung": aktuell, "aktueller_text": geltend.get("text") or ""})
		geaendert = True
	for f in antwort.get("fassungen") or []:
		if f.get("nummer") in bekannt:
			continue
		doc = frappe.get_doc(
			{
				"doctype": "TC KI Anweisung",
				"nummer": f["nummer"],
				"zustand": "Veröffentlicht",
				"text": f.get("text") or "",
				"notiz": f.get("notiz") or (_("Fassung im Code") if f["nummer"] == 1 else ""),
				"ergebnis": _ergebnis(f.get("ergebnis")),
				"veroeffentlicht_am": (f.get("erstellt_am") or "").replace("T", " ")[:19] or None,
			}
		)
		doc.flags.tc_abgleich = True
		doc.insert(ignore_permissions=True)
		bekannt[f["nummer"]] = doc.name
		geaendert = True
	for nummer, name in bekannt.items():
		soll = int(nummer == aktuell)
		if frappe.db.get_value("TC KI Anweisung", name, "geltend") != soll:
			frappe.db.set_value("TC KI Anweisung", name, "geltend", soll, update_modified=False)
			geaendert = True
	return geaendert


# --- Smart je Träger -----------------------------------------------------------------------


def kunde_gespeichert(doc, method=None):
	"""Customer.on_update: Smart an/aus und Modell dieses Trägers ans Produkt."""
	if doc.is_new() or not (doc.has_value_changed("tc_ki_aus") or doc.has_value_changed("tc_ki_modell")):
		return
	vorher = doc.get_doc_before_save()
	if not vorher:
		return
	nummer = kundennummer(doc.name)
	if not nummer or not doc.get("tc_mandant_id"):
		frappe.throw(_("Smart lässt sich erst einstellen, wenn der Mandant im Produkt angelegt ist."))
	return auftrag_anlegen("ki_traeger", nummer, {"kundennummer": nummer, "kunde": doc.name, "stand": _stand()}, kunde=doc.name)


def kunde_pruefen(doc, method=None):
	"""Customer.validate: Smart je Träger ändern nur die Pflegerollen; eigenes Modell nur aus der Liste des Produkts."""
	modell = (doc.get("tc_ki_modell") or "").strip()
	doc.tc_ki_modell = modell
	vorher = doc.get_doc_before_save() if not doc.is_new() else None
	alt = (vorher.get("tc_ki_aus") or 0, vorher.get("tc_ki_modell") or "") if vorher else (0, "")
	if (doc.get("tc_ki_aus") or 0, modell) != alt and frappe.session.user != "Administrator":
		if not set(frappe.get_roles()) & set(KI_PFLEGE_ROLLEN):
			frappe.throw(_("Smart für einen Träger ändert nur die Technik."), frappe.PermissionError)
	if not modell:
		return
	modelle = [m["modell"] for m in json.loads(frappe.db.get_single_value(KI, "modelle") or "[]")]
	if modelle and modell not in modelle:
		frappe.throw(_("Das Modell {0} kennt das Produkt nicht. Zulässig: {1}").format(modell, ", ".join(modelle)))


def ki_traeger_abholen(kunde: str, nummer: str) -> dict | None:
	"""Smart dieses Trägers aus dem Produkt lesen (Änderung über den Notweg der Plattform).

	Gibt die geänderten Felder zurück, sonst None. Ein offener Auftrag hat Vorrang: Dann wird nichts überschrieben."""
	if _offen("ki_traeger", nummer):
		return None
	_status, antwort = aufruf("GET", f"/mandanten/{nummer}/ki")
	antwort = antwort or {}
	neu = {"tc_ki_aus": int(not antwort.get("aktiv", True)), "tc_ki_modell": antwort.get("modell") or ""}
	alt = frappe.db.get_value("Customer", kunde, list(neu), as_dict=True) or {}
	if (int(alt.get("tc_ki_aus") or 0), alt.get("tc_ki_modell") or "") == (neu["tc_ki_aus"], neu["tc_ki_modell"]):
		return None
	frappe.db.set_value("Customer", kunde, neu, update_modified=False)
	return neu


def ki_traeger_aufruf(nutzlast: dict):
	werte = frappe.db.get_value("Customer", nutzlast["kunde"], ["tc_ki_aus", "tc_ki_modell"], as_dict=True) or {}
	daten = {"aktiv": not werte.get("tc_ki_aus"), "modell": werte.get("tc_ki_modell") or None}
	return "PUT", f"/mandanten/{nutzlast['kundennummer']}/ki", daten


# --- Lesen ---------------------------------------------------------------------------------


@frappe.whitelist()
def abholen(was: str = "alles") -> bool:
	"""Stand aus dem Produkt holen (beim Öffnen einer Maske und auf Knopfdruck). Gibt zurück, ob sich etwas änderte."""
	lesbar = any(frappe.has_permission(d, "read") for d in (PAKETE_DT, KI, "TC KI Anweisung", "TC Plattform Einstellungen"))
	if not lesbar:
		frappe.throw(_("Keine Berechtigung."), frappe.PermissionError)
	# Grund, warum nicht gelesen werden konnte; Seiten mit eigenem Aufbau zeigen ihn an (plattform_verwaltung)
	frappe.flags.tc_nicht_verbunden = produkt_nicht_verbunden()
	if frappe.flags.tc_nicht_verbunden:
		return False
	geaendert = False
	try:
		if was in ("alles", "pakete"):
			geaendert |= pakete_uebernehmen(aufruf("GET", "/pakete")[1] or {})
		if was in ("alles", "ki"):
			geaendert |= ki_uebernehmen(aufruf("GET", "/ki")[1] or {})
		if was in ("alles", "anweisungen"):
			geaendert |= anweisungen_abholen()
		if was in ("alles", "einstellungen"):
			geaendert |= frappe.get_attr("tc_backoffice.plattform_einstellungen.abholen")()
	except ProduktFehler as e:
		grund = frappe.flags.tc_nicht_verbunden = produkt_nicht_verbunden(e)
		if frappe.request:
			text = (
				_("{0} Angezeigt wird der zuletzt gelesene Stand.").format(grund)
				if grund
				else _("Das Produkt ist gerade nicht erreichbar ({0}). Angezeigt wird der zuletzt gelesene Stand.").format(e.kennung)
			)
			frappe.msgprint(text, title=_("Produkt nicht verbunden") if grund else None, indicator="orange")
		return False
	return geaendert


def stuendlich():
	"""Planer: Stand aus dem Produkt, damit Änderungen in der Plattform (Notweg) hier sichtbar werden."""
	if dienst_aktiv("produkt"):
		abholen()
