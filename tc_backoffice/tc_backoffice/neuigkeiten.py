"""BO-20: „Was ist neu?“ und geplante Aktualisierung werden in ERPNext gepflegt und ans Produkt übergeben.

Jede Übergabe läuft über die Warteschlange „TC Produktauftrag“ (BO-08): Art „neuigkeit“ mit dem
Schlüssel des Eintrags, Art „wartung“ mit dem festen Schlüssel „wartung“ (das Produkt kennt genau
ein Zeitfenster). Aufträge derselben Art und desselben Schlüssels laufen streng nacheinander, damit
„veröffentlichen“ nie vor dem Anlegen und „absagen“ nie vor dem Eintragen beim Produkt ankommt.
"""

import re
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.utils import get_datetime, get_system_timezone, now_datetime

from tc_backoffice.produkt import ProduktFehler, aufruf, auftrag_anlegen
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import dienst_aktiv

WARTUNG = "wartung"
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
STEUERZEICHEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
AKTION_ZUSTAND = {"veroeffentlichen": "Veröffentlicht", "zurueckziehen": "Zurückgezogen"}
# Art eines Eintrags: Beschriftung hier → Kennung im Produkt (changelog/entries.ts, CHANGELOG_KINDS)
ARTEN = {"Neu": "neu", "Verbessert": "verbessert", "Behoben": "behoben"}
# Geplante Aktualisierung wie im Produkt (maintenance/index.ts): höchstens 24 Stunden, Hinweis bis 200 Zeichen ohne Kontaktdaten
HINWEIS_LAENGE = 200
FENSTER_STUNDEN = 24
TELEFON = re.compile(r"\d(?:[ /-]?\d){5,}")
# Vorlauf der Ankündigung: Plattform-Einstellung platform.maintenance_lead_hours (plans.ts), 1 bis 168 Stunden, Vorschlag 24
VORLAUF = (1, 168)
VORLAUF_VORSCHLAG = 24
PRODUKT_ZUSTAND = {"entwurf": "Entwurf", "veroeffentlicht": "Veröffentlicht", "zurueckgezogen": "Zurückgezogen"}


def reiner_text(wert: str | None, feld: str, hoechstens: int) -> str:
	"""Prüft Text für das Produkt: reiner Text, Länge, keine E-Mail-Adressen."""
	wert = (wert or "").strip()
	if len(wert) > hoechstens:
		frappe.throw(_("{0}: höchstens {1} Zeichen.").format(feld, hoechstens))
	if STEUERZEICHEN.search(wert):
		frappe.throw(_("{0}: Steuerzeichen sind nicht erlaubt.").format(feld))
	if EMAIL.search(wert):
		frappe.throw(_("{0}: Bitte keine E-Mail-Adressen eintragen.").format(feld))
	return wert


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


def neuigkeit_aktion(name: str, aktion: str) -> str:
	doc = frappe.get_doc("TC Neuigkeit", name)
	doc.check_permission("write")
	erlaubt = {"veroeffentlichen": ("Entwurf", "Zurückgezogen"), "zurueckziehen": ("Veröffentlicht",)}[aktion]
	if doc.zustand not in erlaubt:
		frappe.throw(_("Im Zustand „{0}“ ist das nicht möglich.").format(_(doc.zustand)))
	doc.zustand = AKTION_ZUSTAND[aktion]
	if aktion == "veroeffentlichen":
		doc.veroeffentlicht_am = now_datetime()
	doc.flags.tc_aktion = True
	doc.save()
	return auftrag_anlegen("neuigkeit", doc.name, {"aktion": aktion, "schluessel": doc.name, "stand": _stand()})


@frappe.whitelist(methods=["POST"])
def veroeffentlichen(name: str) -> str:
	return neuigkeit_aktion(name, "veroeffentlichen")


@frappe.whitelist(methods=["POST"])
def zurueckziehen(name: str) -> str:
	return neuigkeit_aktion(name, "zurueckziehen")


def nach_erfolg_neuigkeit(auftrag, antwort):
	"""Bestätigten Zustand aus der Antwort des Produkts am Eintrag vermerken."""
	schluessel = (antwort or {}).get("schluessel")
	if schluessel and frappe.db.exists("TC Neuigkeit", schluessel):
		stand = PRODUKT_ZUSTAND.get(antwort.get("zustand"), antwort.get("zustand") or "")
		frappe.db.set_value("TC Neuigkeit", schluessel, "stand_im_produkt", stand, update_modified=False)


@frappe.whitelist()
def funktionen() -> list[dict]:
	"""Funktionsschlüssel des Produkts für das Feld „Funktion“; eine Stunde zwischengespeichert."""
	if not frappe.has_permission("TC Neuigkeit", "write"):
		frappe.throw(_("Keine Berechtigung."), frappe.PermissionError)
	if not dienst_aktiv("produkt"):
		return []
	liste = frappe.cache.get_value("tc_produkt_funktionen")
	if liste is None:
		try:
			_status, liste = aufruf("GET", "/funktionen")
		except ProduktFehler:
			return []
		liste = [{"schluessel": f.get("schluessel"), "name": f.get("name")} for f in (liste or []) if f.get("schluessel")]
		frappe.cache.set_value("tc_produkt_funktionen", liste, expires_in_sec=3600)
	return liste


# --- Geplante Aktualisierung ---------------------------------------------------------------


def _wartung_auftrag(aktion: str, name: str, daten: dict | None = None) -> str:
	nutzlast = {"aktion": aktion, "name": name, "stand": _stand()}
	if daten is not None:
		nutzlast["daten"] = daten
	return auftrag_anlegen(WARTUNG, WARTUNG, nutzlast)


@frappe.whitelist(methods=["POST"])
def eintragen(name: str) -> str:
	doc = frappe.get_doc("TC Aktualisierung", name)
	doc.check_permission("write")
	if doc.zustand != "Entwurf":
		frappe.throw(_("Eingetragen wird nur ein Entwurf."))
	if get_datetime(doc.ende) <= now_datetime():
		frappe.throw(_("Das Zeitfenster ist schon vorbei."))
	# Das Produkt kennt genau ein Zeitfenster: ein eingetragenes wird ersetzt.
	for alt in frappe.get_all("TC Aktualisierung", filters={"zustand": "Eingetragen", "name": ["!=", name]}, pluck="name"):
		frappe.db.set_value("TC Aktualisierung", alt, {"zustand": "Ersetzt", "stand_im_produkt": ""})
		frappe.get_doc("TC Aktualisierung", alt).add_comment("Info", _("Ersetzt durch {0}.").format(name))
	doc.zustand = "Eingetragen"
	doc.flags.tc_aktion = True
	doc.save()
	daten = {
		"beginn": zeitpunkt(doc.beginn),
		"ende": zeitpunkt(doc.ende),
		"hinweis": doc.hinweis or "",
		"vorlauf_stunden": doc.vorlauf_stunden or VORLAUF_VORSCHLAG,
	}
	return _wartung_auftrag("eintragen", doc.name, daten)


@frappe.whitelist(methods=["POST"])
def absagen(name: str) -> str:
	doc = frappe.get_doc("TC Aktualisierung", name)
	doc.check_permission("write")
	if doc.zustand != "Eingetragen":
		frappe.throw(_("Abgesagt wird nur ein eingetragenes Zeitfenster."))
	doc.zustand = "Abgesagt"
	doc.flags.tc_aktion = True
	doc.save()
	return _wartung_auftrag("absagen", doc.name)


def nach_erfolg_wartung(auftrag, _antwort):
	import json

	nutzlast = json.loads(auftrag.nutzlast or "{}")
	name = nutzlast.get("name")
	if name and frappe.db.exists("TC Aktualisierung", name):
		stand = {"eintragen": "Eingetragen", "absagen": "Abgesagt"}[nutzlast["aktion"]]
		frappe.db.set_value("TC Aktualisierung", name, "stand_im_produkt", stand, update_modified=False)
