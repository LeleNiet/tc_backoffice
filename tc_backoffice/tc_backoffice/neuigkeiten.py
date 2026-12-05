"""BO-20: „Was ist neu?“ und geplante Aktualisierung werden in ERPNext gepflegt und ans Produkt übergeben.

Jede Übergabe läuft über die Warteschlange „TC Produktauftrag“ (BO-08): Art „neuigkeit“ mit dem
Schlüssel des Eintrags, Art „wartung“ mit dem festen Schlüssel „wartung“ (das Produkt kennt genau
ein Zeitfenster). Aufträge derselben Art und desselben Schlüssels laufen streng nacheinander, damit
„veröffentlichen“ nie vor dem Anlegen und „absagen“ nie vor dem Eintragen beim Produkt ankommt.
"""

import re
import unicodedata
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.utils import get_datetime, get_system_timezone, now_datetime

from tc_backoffice.plattform_einstellungen import VORLAUF_GRENZEN, VORLAUF_VORSCHLAG
from tc_backoffice.produkt import ProduktFehler, aufruf, auftrag_anlegen
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import dienst_aktiv

WARTUNG = "wartung"
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
STEUERZEICHEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Übergänge wie im Produkt (changelog/entries.ts): Entwurf → veröffentlicht → zurückgezogen → (wieder) Entwurf
UEBERGANG = {"veroeffentlichen": ("Entwurf", "Veröffentlicht"), "zurueckziehen": ("Veröffentlicht", "Zurückgezogen"), "entwurf": ("Zurückgezogen", "Entwurf")}
# Unsichtbare Formatzeichen (Unicode Cf, z. B. U+202E) außer den Verbindern U+200C und U+200D, wie im Produkt
VERBINDER = {"\u200c", "\u200d"}
# Wortlaut der Plattform (texts.ts whatsnew.*)
TEXT_NEUIGKEIT = {
	"art": _("Bitte wählen Sie die Art."),
	"titel_fehlt": _("Bitte geben Sie einen Titel an."),
	"titel": _("Bitte geben Sie einen einzeiligen Titel bis 120 Zeichen ohne E-Mail-Adresse und ohne Steuerzeichen an."),
	"text_fehlt": _("Bitte geben Sie einen Text an."),
	"text": _("Bitte geben Sie einen Text bis 4000 Zeichen ohne E-Mail-Adresse und ohne Steuerzeichen an."),
	"geaendert": _("Der Eintrag wurde inzwischen geändert oder hat seinen Zustand gewechselt. Die Liste ist neu geladen; bitte prüfen Sie den aktuellen Stand."),
}
# Art eines Eintrags: Beschriftung hier → Kennung im Produkt (changelog/entries.ts, CHANGELOG_KINDS)
ARTEN = {"Neu": "neu", "Verbessert": "verbessert", "Behoben": "behoben"}
# Geplante Aktualisierung wie im Produkt (maintenance/index.ts): höchstens 24 Stunden, Hinweis bis 200 Zeichen ohne Kontaktdaten
HINWEIS_LAENGE = 200
FENSTER_STUNDEN = 24
TELEFON = re.compile(r"\d(?:[ /-]?\d){5,}")
PRODUKT_ZUSTAND = {"entwurf": "Entwurf", "veroeffentlicht": "Veröffentlicht", "zurueckgezogen": "Zurückgezogen"}


def formatzeichen(wert: str) -> bool:
	return any(unicodedata.category(z) == "Cf" and z not in VERBINDER for z in wert)


def zeitpunkt(wert) -> str:
	"""Datetime aus Frappe (Ortszeit des Systems) als ISO 8601 mit Zeitzone."""
	return get_datetime(wert).replace(tzinfo=ZoneInfo(get_system_timezone())).isoformat()


def _stand() -> str:
	"""Zeitpunkt in der Nutzlast: Zwei gleiche Aktionen nacheinander bleiben zwei Aufträge."""
	return now_datetime().isoformat()


# --- „Was ist neu?“ ------------------------------------------------------------------------


def neuigkeit_uebergeben(doc) -> str:
	daten = {"schluessel": doc.name, "art": ARTEN[doc.art or "Neu"], "titel": doc.titel, "text": doc.text, "funktion": doc.funktion or None}
	return auftrag_anlegen("neuigkeit", doc.name, {"aktion": "speichern", "schluessel": doc.name, "daten": daten, "stand": _stand()})


def neuigkeit_pruefen(doc):
	"""Regeln des Produkts mit dem Wortlaut der Plattform: Art aus der Liste, Titel einzeilig bis 120, Text bis 4000 Zeichen,
	reiner Text ohne Steuer- und Formatzeichen und ohne E-Mail-Adressen."""
	if doc.art not in ARTEN:
		frappe.throw(TEXT_NEUIGKEIT["art"])
	for feld, hoechstens in (("titel", 120), ("text", 4000)):
		wert = (doc.get(feld) or "").strip()
		if not wert:
			frappe.throw(TEXT_NEUIGKEIT[f"{feld}_fehlt"])
		zeilen = feld == "titel" and ("\n" in wert or "\r" in wert)
		if len(wert) > hoechstens or zeilen or STEUERZEICHEN.search(wert) or formatzeichen(wert) or EMAIL.search(wert):
			frappe.throw(TEXT_NEUIGKEIT[feld])
		doc.set(feld, wert)


def neuigkeit_aktion(name: str, aktion: str, stand: str | None = None) -> str:
	"""Übergang mit dem gelesenen Stand (`modified`): Hat jemand inzwischen geändert, lehnt der Server ab wie die Plattform."""
	doc = frappe.get_doc("TC Neuigkeit", name)
	doc.check_permission("write")
	von, nach = UEBERGANG[aktion]
	if (stand and str(doc.modified) != str(get_datetime(stand))) or doc.zustand != von:
		frappe.throw(TEXT_NEUIGKEIT["geaendert"], title=_("Inzwischen geändert"))
	doc.zustand = nach
	if aktion == "veroeffentlichen":
		doc.veroeffentlicht_am = now_datetime()
	elif aktion == "entwurf":
		doc.veroeffentlicht_am = None  # erneutes Veröffentlichen macht den Eintrag wieder ungelesen
	doc.flags.tc_aktion = True
	doc.save()
	return auftrag_anlegen("neuigkeit", doc.name, {"aktion": aktion, "schluessel": doc.name, "stand": _stand()})


@frappe.whitelist(methods=["POST"])
def veroeffentlichen(name: str, stand: str | None = None) -> str:
	return neuigkeit_aktion(name, "veroeffentlichen", stand)


@frappe.whitelist(methods=["POST"])
def zurueckziehen(name: str, stand: str | None = None) -> str:
	return neuigkeit_aktion(name, "zurueckziehen", stand)


@frappe.whitelist(methods=["POST"])
def wieder_entwurf(name: str, stand: str | None = None) -> str:
	return neuigkeit_aktion(name, "entwurf", stand)


def nach_erfolg_neuigkeit(auftrag, antwort):
	"""Bestätigten Zustand aus der Antwort des Produkts am Eintrag vermerken."""
	schluessel = (antwort or {}).get("schluessel")
	if schluessel and frappe.db.exists("TC Neuigkeit", schluessel):
		stand = PRODUKT_ZUSTAND.get(antwort.get("zustand"), antwort.get("zustand") or "")
		frappe.db.set_value("TC Neuigkeit", schluessel, "stand_im_produkt", stand, update_modified=False)


@frappe.whitelist()
def funktionen() -> dict:
	"""Funktionen des Produkts für „Nur bei Funktion“; eine Stunde zwischengespeichert. `fehler`: Liste nicht lesbar
	(die Maske sagt dann wie die Plattform, dass neue Einträge für alle Träger gelten)."""
	if not frappe.has_permission("TC Neuigkeit", "write"):
		frappe.throw(_("Keine Berechtigung."), frappe.PermissionError)
	if not dienst_aktiv("produkt"):
		return {"funktionen": [], "fehler": False}
	liste = frappe.cache.get_value("tc_produkt_funktionen")
	if liste is None:
		try:
			_status, liste = aufruf("GET", "/funktionen")
		except ProduktFehler:
			return {"funktionen": [], "fehler": True}
		liste = [{"schluessel": f.get("schluessel"), "name": f.get("name")} for f in (liste or []) if f.get("schluessel")]
		frappe.cache.set_value("tc_produkt_funktionen", liste, expires_in_sec=3600)
	return {"funktionen": liste, "fehler": False}


# --- Geplante Aktualisierung ---------------------------------------------------------------

# Wortlaut der Plattform (texts.ts maintenance.*)
TEXT_WARTUNG = {
	"zusatz": _("Der Hinweistext darf keine E-Mail-Adresse, keine Telefonnummer (sechs oder mehr Ziffern) und keine Steuerzeichen enthalten."),
	"zusatz_lang": _("Der Zusatz für die Träger hat höchstens 200 Zeichen."),
	"reihenfolge": _("Das Ende muss nach dem Beginn liegen."),
	"zu_lang": _("Ein Aktualisierungsfenster dauert höchstens 24 Stunden."),
	"tag_vorbei": _("Der Tag darf nicht in der Vergangenheit liegen."),
	"vorbei": _("Das voraussichtliche Ende liegt schon in der Vergangenheit. Bitte ein künftiges Fenster eintragen."),
	"umstellung": _("Beginn oder Ende geht so nicht: Das Fenster dauert höchstens 24 Stunden, und Uhrzeiten, die es wegen der Zeitumstellung doppelt oder gar nicht gibt (z. B. 02:30 Uhr in der Nacht der Zeitumstellung), sind nicht möglich."),
	"geaendert": _("Die Angaben wurden inzwischen geändert. Die Ansicht ist neu geladen; bitte prüfen Sie den aktuellen Stand."),
	"vorlauf": _("Bitte ganze Stunden von 1 bis 168 angeben."),
}
AKTUALISIERUNG = "TC Aktualisierung"


def _eindeutig(wert) -> bool:
	"""Gibt es die Ortszeit genau einmal? Nicht in der Lücke (Frühjahr) und nicht in der doppelten Stunde (Herbst)."""
	zone = ZoneInfo(get_system_timezone())
	erst, zweit = wert.replace(tzinfo=zone, fold=0), wert.replace(tzinfo=zone, fold=1)
	return erst.utcoffset() == zweit.utcoffset() and erst.astimezone(ZoneInfo("UTC")).astimezone(zone).replace(tzinfo=None) == wert


def wartung_pruefen(doc, inhalt_neu: bool):
	"""Regeln des Produkts (maintenance/index.ts) mit dem Wortlaut der Plattform."""
	doc.hinweis = (doc.hinweis or "").strip()
	if len(doc.hinweis) > HINWEIS_LAENGE:
		frappe.throw(TEXT_WARTUNG["zusatz_lang"])
	if STEUERZEICHEN.search(doc.hinweis) or formatzeichen(doc.hinweis) or EMAIL.search(doc.hinweis) or TELEFON.search(doc.hinweis):
		frappe.throw(TEXT_WARTUNG["zusatz"])
	beginn, ende = get_datetime(doc.beginn), get_datetime(doc.ende)
	if ende <= beginn:
		frappe.throw(TEXT_WARTUNG["reihenfolge"])
	if not (_eindeutig(beginn) and _eindeutig(ende)):
		frappe.throw(TEXT_WARTUNG["umstellung"])
	if (get_datetime(zeitpunkt(ende)) - get_datetime(zeitpunkt(beginn))).total_seconds() > FENSTER_STUNDEN * 3600:
		frappe.throw(TEXT_WARTUNG["zu_lang"])
	if inhalt_neu and beginn.date() < now_datetime().date():
		frappe.throw(TEXT_WARTUNG["tag_vorbei"])


def vorschau(doc) -> str:
	"""So sehen es die Träger (maintenance.preview_text)."""
	beginn, ende = get_datetime(doc.beginn), get_datetime(doc.ende)
	text = _("Geplante Aktualisierung am {0}, {1} bis {2} Uhr. {3}").format(
		beginn.strftime("%d.%m.%Y"), beginn.strftime("%H:%M"), ende.strftime("%H:%M"), doc.hinweis or ""
	)
	return text.strip()


def _wartung_auftrag(aktion: str, name: str, daten: dict | None = None) -> str:
	# Die Kennungen der Aktion („eintragen“, „absagen“) bleiben, damit offene Aufträge weiterlaufen
	nutzlast = {"aktion": aktion, "name": name, "stand": _stand()}
	if daten is not None:
		nutzlast["daten"] = daten
	return auftrag_anlegen(WARTUNG, WARTUNG, nutzlast)


def _aktualisierung(name: str, stand: str | None, zustand: str):
	doc = frappe.get_doc(AKTUALISIERUNG, name)
	doc.check_permission("write")
	if (stand and str(doc.modified) != str(get_datetime(stand))) or doc.zustand != zustand:
		frappe.throw(TEXT_WARTUNG["geaendert"], title=_("Inzwischen geändert"))
	return doc


def angekuendigt(ausser: str | None = None) -> list[str]:
	"""Angekündigte Fenster, die noch nicht vorbei sind (das Produkt kennt genau eines)."""
	return frappe.get_all(AKTUALISIERUNG, filters={"zustand": "Angekündigt", "ende": [">", now_datetime()], "name": ["!=", ausser or ""]}, pluck="name")


@frappe.whitelist(methods=["POST"])
def ankuendigen(name: str, stand: str | None = None) -> str:
	"""„Ankündigen“: Das Fenster geht an alle Träger; ein schon angekündigtes wird ersetzt (die Maske fragt vorher)."""
	doc = _aktualisierung(name, stand, "Entwurf")
	if get_datetime(doc.ende) <= now_datetime():
		frappe.throw(TEXT_WARTUNG["vorbei"])
	for alt in frappe.get_all(AKTUALISIERUNG, filters={"zustand": "Angekündigt", "name": ["!=", name]}, pluck="name"):
		frappe.db.set_value(AKTUALISIERUNG, alt, {"zustand": "Ersetzt", "stand_im_produkt": ""})
		frappe.get_doc(AKTUALISIERUNG, alt).add_comment("Info", _("Ersetzt durch {0}.").format(name))
	doc.zustand = "Angekündigt"
	doc.angekuendigt_am = now_datetime()
	doc.flags.tc_aktion = True
	doc.save()
	# Ohne Vorlauf: der ist eine eigene Plattform-Einstellung (plattform_einstellungen.py) und bleibt im Produkt, wie er ist
	daten = {"beginn": zeitpunkt(doc.beginn), "ende": zeitpunkt(doc.ende), "hinweis": doc.hinweis or ""}
	return _wartung_auftrag("eintragen", doc.name, daten)


@frappe.whitelist(methods=["POST"])
def zuruecknehmen(name: str, stand: str | None = None) -> str:
	"""„Zurücknehmen“: Der Hinweis verschwindet bei allen Trägern."""
	doc = _aktualisierung(name, stand, "Angekündigt")
	doc.zustand = "Zurückgenommen"
	doc.flags.tc_aktion = True
	doc.save()
	return _wartung_auftrag("absagen", doc.name)


@frappe.whitelist()
def wartung_uebersicht() -> dict:
	"""Kopf der Seite: angekündigtes Fenster mit Vorschau und Vorlauf der Ankündigung."""
	frappe.has_permission(AKTUALISIERUNG, "read", throw=True)
	aktiv = angekuendigt()
	doc = frappe.get_doc(AKTUALISIERUNG, aktiv[0]) if aktiv else None
	return {
		"aktiv": {"name": doc.name, "tag": get_datetime(doc.beginn).strftime("%d.%m.%Y"), "vorschau": vorschau(doc)} if doc else None,
		"vorlauf": int(frappe.db.get_single_value("TC Plattform Einstellungen", "vorlauf_stunden") or VORLAUF_VORSCHLAG),
		"darf": bool(frappe.has_permission(AKTUALISIERUNG, "write")),
	}


@frappe.whitelist(methods=["POST"])
def vorlauf_speichern(stunden) -> int:
	"""„Vorlauf der Ankündigung bearbeiten“: Plattform-Einstellung, geht als eigener Auftrag ans Produkt."""
	frappe.has_permission(AKTUALISIERUNG, "write", throw=True)
	try:
		wert = int(str(stunden).strip())
	except ValueError:
		frappe.throw(TEXT_WARTUNG["vorlauf"])
	if str(wert) != str(stunden).strip() or not VORLAUF_GRENZEN[0] <= wert <= VORLAUF_GRENZEN[1]:
		frappe.throw(TEXT_WARTUNG["vorlauf"])
	einstellungen = frappe.get_single("TC Plattform Einstellungen")
	einstellungen.vorlauf_stunden = wert
	einstellungen.save(ignore_permissions=True)
	return wert


def nach_erfolg_wartung(auftrag, _antwort):
	import json

	nutzlast = json.loads(auftrag.nutzlast or "{}")
	name = nutzlast.get("name")
	if name and frappe.db.exists(AKTUALISIERUNG, name):
		stand = {"eintragen": "Angekündigt", "absagen": "Zurückgenommen"}[nutzlast["aktion"]]
		frappe.db.set_value(AKTUALISIERUNG, name, "stand_im_produkt", stand, update_modified=False)
