"""Plattform-Einstellungen für alle Träger, im Backoffice gepflegt, im Produkt angewandt.

Wie auf der Seite „Pakete“ der Plattform (PlansPages.tsx): „Regeln für Pakete“ (plans.change_on), „Gesperrte
E-Mail-Domains“ (mail.blocked_domains, MailBlockSection.tsx), „Wetter auf der Startseite“ (startseite.wetter,
WetterSection.tsx) und der Vorlauf der geplanten Aktualisierung (platform.maintenance_lead_hours, MaintenanceSection.tsx). Im Backoffice auf einer eigenen Seite (Wunsch Nutzer 5.12.2026).

Jede geänderte Einstellung ist ein eigener Auftrag (Art „einstellung“, Schlüssel = Name der Einstellung), streng
nacheinander je Einstellung. Die Nutzlast entsteht erst beim Ausführen aus der Maske und trägt den zuletzt gelesenen
Stand; hat jemand in der Plattform inzwischen geändert, antwortet das Produkt 409 und die Maske zeigt den Fehler.
"""

import json
import re

import frappe
from frappe import _
from frappe.utils import now_datetime

from tc_backoffice.produkt import auftrag_anlegen

DT = "TC Plattform Einstellungen"
UEBERGEBEN, IM_PRODUKT, FEHLER = "Wird übergeben", "Im Produkt", "Fehler"

# Werte wie im Produkt (plans.ts), Beschriftung wie in der Plattform (texts.ts plans.rules.*)
PAKETWECHSEL = {"Ab jedem Tag ab heute": "any_day", "Nur ab einem Monatsersten": "month_start"}
MAX_DOMAINS = 50
# Wie mailsperre-logic.ts und src/lib/mail-sperrliste.ts
DOMAIN = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")
VORGABE_DOMAINS = ["azav-pilot.de"]


def _domains(doc) -> list[str]:
	return [z.domain for z in doc.get("domains") or []]


def _wert(doc, schluessel: str):
	if schluessel == "plans.change_on":
		return PAKETWECHSEL.get(doc.paketwechsel_ab, "any_day")
	if schluessel == "mail.blocked_domains":
		return _domains(doc)
	if schluessel == VORLAUF:
		return int(doc.vorlauf_stunden or VORLAUF_VORSCHLAG)
	return doc.wetter == "An"


# Vorlauf der Ankündigung einer geplanten Aktualisierung (MaintenanceSection.tsx): ganze Stunden 1 bis 168, Vorschlag 24
VORLAUF = "platform.maintenance_lead_hours"
VORLAUF_GRENZEN = (1, 168)
VORLAUF_VORSCHLAG = 24
EINSTELLUNGEN = ("plans.change_on", "mail.blocked_domains", "startseite.wetter", VORLAUF)


def domain_vereinheitlichen(wert: str) -> str:
	"""Wie die Plattform: Leerraum, führendes „@“ und abschließender Punkt fallen weg, klein."""
	return (wert or "").strip().lower().removeprefix("@").removesuffix(".")


def pruefen(doc):
	if doc.vorlauf_stunden is None or doc.vorlauf_stunden == "":
		doc.vorlauf_stunden = VORLAUF_VORSCHLAG
	if not VORLAUF_GRENZEN[0] <= int(doc.vorlauf_stunden) <= VORLAUF_GRENZEN[1]:
		frappe.throw(_("Bitte ganze Stunden von 1 bis 168 angeben."))
	gesehen = []
	for zeile in doc.get("domains") or []:
		zeile.domain = domain_vereinheitlichen(zeile.domain)
		if not DOMAIN.match(zeile.domain):
			frappe.throw(_("Bitte eine Domain wie „beispiel.de“ angeben.") + f" ({zeile.domain or '–'})")
		if zeile.domain in gesehen:
			frappe.throw(_("Diese Domain ist schon gesperrt.") + f" ({zeile.domain})")
		gesehen.append(zeile.domain)
	if len(gesehen) > MAX_DOMAINS:
		frappe.throw(_("Es lassen sich höchstens 50 Domains sperren."))


def _erstanlage(doc) -> bool:
	return bool(frappe.flags.in_install or doc.flags.ignore_validate)


def gespeichert(doc):
	"""on_update: je geänderte Einstellung ein Auftrag ans Produkt."""
	if doc.flags.tc_abgleich or _erstanlage(doc):
		return
	vorher = doc.get_doc_before_save()
	geaendert = [s for s in EINSTELLUNGEN if vorher is None or _wert(vorher, s) != _wert(doc, s)]
	if not geaendert:
		return
	frappe.db.set_single_value(DT, {"uebergabe": UEBERGEBEN, "letzter_fehler": ""})
	for schluessel in geaendert:
		auftrag_anlegen("einstellung", schluessel, {"schluessel": schluessel, "zeit": now_datetime().isoformat()})


def _staende() -> dict:
	return json.loads(frappe.db.get_single_value(DT, "staende") or "{}")


def aufruf(nutzlast: dict):
	"""Aufruf der Warteschlange: Wert aus der Maske, Stand wie zuletzt gelesen."""
	schluessel = nutzlast["schluessel"]
	doc = frappe.get_single(DT)
	return "PUT", f"/einstellungen/{schluessel}", {"wert": _wert(doc, schluessel), "stand": _staende().get(schluessel, 0)}


def hinweis_wetter(antwort: dict) -> str:
	if not antwort.get("stand") or not antwort.get("geaendert_am"):
		return _("Es gilt die Voreinstellung (aus).")
	zeit = frappe.utils.get_datetime(antwort["geaendert_am"].replace("Z", "+00:00")).replace(tzinfo=None)
	return _("Zuletzt geändert am {0}.").format(frappe.utils.format_datetime(zeit, "dd.MM.yyyy HH:mm"))


def _offen(schluessel: str) -> bool:
	return bool(frappe.db.exists("TC Produktauftrag", {"art": "einstellung", "kundennummer": schluessel, "status": "Offen"}))


def uebernehmen(schluessel: str, antwort: dict, erzwingen: bool = False) -> bool:
	"""Stand einer Einstellung aus dem Produkt in die Maske. Gibt zurück, ob sich etwas geändert hat."""
	if schluessel not in EINSTELLUNGEN or "wert" not in (antwort or {}):
		return False
	if not erzwingen and _offen(schluessel):
		return False
	doc = frappe.get_single(DT)
	wert = antwort["wert"]
	geaendert = _wert(doc, schluessel) != wert
	vorher = _bild(doc)
	if schluessel == "plans.change_on":
		doc.paketwechsel_ab = next((k for k, v in PAKETWECHSEL.items() if v == wert), doc.paketwechsel_ab)
	elif schluessel == "mail.blocked_domains":
		doc.set("domains", [{"domain": d} for d in wert or []])
	elif schluessel == VORLAUF:
		doc.vorlauf_stunden = int(wert)
	else:
		doc.wetter = "An" if wert else "Aus"
		doc.wetter_hinweis = hinweis_wetter(antwort)
	staende = _staende()
	staende[schluessel] = int(antwort.get("stand") or 0)
	doc.staende = json.dumps(staende, sort_keys=True)
	if not any(_offen(s) for s in EINSTELLUNGEN if s != schluessel):
		doc.uebergabe, doc.letzter_fehler = IM_PRODUKT, ""
	if _bild(doc) == vorher:
		# Nichts Neues: nur den Zeitpunkt vermerken, ohne Speichern (sonst „inzwischen geändert“ beim nächsten Speichern)
		frappe.db.set_single_value(DT, "abgeglichen_am", now_datetime(), update_modified=False)
		return False
	doc.abgeglichen_am = now_datetime()
	doc.flags.tc_abgleich = True
	doc.save(ignore_permissions=True)
	return geaendert


def _bild(doc) -> tuple:
	return (*(json.dumps(_wert(doc, s)) for s in EINSTELLUNGEN), doc.wetter_hinweis, doc.staende, doc.uebergabe, doc.letzter_fehler)


def bestaetigt(auftrag, antwort):
	uebernehmen(json.loads(auftrag.nutzlast or "{}").get("schluessel") or auftrag.kundennummer, antwort or {}, erzwingen=True)


def fehler(auftrag):
	frappe.db.set_single_value(DT, {"uebergabe": FEHLER, "letzter_fehler": auftrag.letzter_fehler})


def abholen() -> bool:
	"""Alle Einstellungen aus dem Produkt lesen (beim Öffnen, auf Knopfdruck, stündlich)."""
	from tc_backoffice.produkt import aufruf as produkt_aufruf

	geaendert = False
	for schluessel in EINSTELLUNGEN:
		geaendert |= uebernehmen(schluessel, produkt_aufruf("GET", f"/einstellungen/{schluessel}")[1] or {})
	return geaendert


def anlegen():
	"""Einrichtung: Vorgaben der Plattform, solange nichts gelesen wurde (gesperrte Domain des Vorsystems)."""
	doc = frappe.get_single(DT)
	if doc.staende or doc.get("domains"):
		return
	doc.paketwechsel_ab = doc.paketwechsel_ab or "Ab jedem Tag ab heute"
	doc.wetter = doc.wetter or "Aus"
	doc.vorlauf_stunden = doc.vorlauf_stunden or VORLAUF_VORSCHLAG
	doc.wetter_hinweis = _("Es gilt die Voreinstellung (aus).")
	doc.set("domains", [{"domain": d} for d in VORGABE_DOMAINS])
	doc.flags.tc_abgleich = True
	doc.save(ignore_permissions=True)
