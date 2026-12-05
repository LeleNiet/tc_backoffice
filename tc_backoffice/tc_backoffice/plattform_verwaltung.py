"""Betreiberseiten der Plattform in App Control: KI (Übersicht, Einstellungen, Meldungen, Rückmeldungen),
Nutzung, Löschprobelauf und Betreiberkonten.

Wie in der Plattform: Gelesen wird bei jedem Öffnen live aus dem Produkt, nichts davon wird im Backoffice
gespeichert (Fragen und Antworten an Smart, Rückmeldungen und Konten gehören dem Produkt). Handlungen gehen
sofort ans Produkt und melden Erfolg oder Fehler gleich; jeder Aufruf steht im Schnittstellenprotokoll.
Die Einstellungen von Smart schreibt die Seite in „TC KI Einstellungen“ und „TC KI Anweisung“; von dort gehen
sie wie bisher als Auftrag ans Produkt (plattform.py).
"""

import json

import frappe
from frappe import _

from tc_backoffice import produkt
from tc_backoffice.produkt import ProduktFehler

# Lesen: wie „operator.view“; Handlungen an Smart und Konten: Technik
LESEN = ("System Manager", "TC Technik", "TC Onboarding Support", "TC Geschäftsführung")
PFLEGEN = ("System Manager", "TC Technik")
FEHLERTEXT = {
	"stand_veraltet": _("Jemand hat die Rückmeldung inzwischen geändert. Die Liste ist neu geladen."),
	"eigenes_konto": _("Das Konto, mit dem das Backoffice angemeldet ist, lässt sich nicht deaktivieren."),
	"letztes_konto": _("Das letzte aktive Betreiberkonto lässt sich nicht deaktivieren."),
}
RUECK_ZUSTAENDE = ("NEU", "ANGENOMMEN", "ERLEDIGT", "ABGELEHNT", "ZURUECKGEZOGEN")
ABLEHNUNG = ("nicht_umsetzbar", "doppelt", "kein_fehler", "sonstiges")


def _lesen():
	frappe.only_for(LESEN)


def _pflegen():
	frappe.only_for(PFLEGEN)


def _rufen(methode: str, pfad: str, daten: dict | None = None):
	try:
		return produkt.aufruf(methode, pfad, daten)[1]
	except ProduktFehler as e:
		text = FEHLERTEXT.get(e.kennung) or e.meldung or e.kennung
		frappe.throw(_("Das Produkt hat abgelehnt: {0}").format(text), title=_("Nicht ausgeführt"))


def _darf_pflegen() -> bool:
	return bool(set(frappe.get_roles()) & set(PFLEGEN))


# --- KI: Übersicht ------------------------------------------------------------------------


@frappe.whitelist()
def ki_uebersicht() -> dict:
	"""Reiter „Übersicht“: Anfragen und Kosten des Monats, Träger mit Nutzung, Websuchen, Tabelle je Träger, Verlauf."""
	_lesen()
	daten = _rufen("GET", "/ki/nutzung") or {}
	pakete = dict(frappe.get_all("TC Mandantenstatus", fields=["name", "paket"], as_list=True))
	for z in daten.get("je_traeger") or []:
		z["paket"] = z.get("paket") or pakete.get(z.get("kundennummer"))
	return daten


# --- KI: Einstellungen --------------------------------------------------------------------

KI_FELDER = ("aktiv", "anbieter", "modell", "region", "fachquellen", "websuchen_je_tag", "kostenwarnung_an", "kostenwarnung",
             "waehrung", "berater", "aufwand", "schluessel_hinweis", "pruefstand_hinweis", "uebergabe", "stand",
             "abgeglichen_am", "letzter_fehler", "modelle", "aktuelle_fassung", "aktueller_text")


@frappe.whitelist()
def ki_einstellungen() -> dict:
	"""Reiter „Einstellungen“: Werte aus „TC KI Einstellungen“ und alle Fassungen der Anweisungen."""
	_lesen()
	# Wie die Plattform: beim Öffnen den Stand des Produkts lesen (Schalter, Werte, Text und Fassungen).
	from tc_backoffice import plattform

	plattform.abholen("ki")
	plattform.abholen("anweisungen")
	doc = frappe.get_single("TC KI Einstellungen")
	werte = {f: doc.get(f) for f in KI_FELDER}
	fassungen = frappe.get_all(
		"TC KI Anweisung",
		fields=["name", "nummer", "zustand", "geltend", "basis_nummer", "veroeffentlicht_am", "notiz", "ergebnis", "letzter_fehler",
		        "pruefstand", "creation"],
		order_by="nummer desc, creation desc",
	)
	for f in fassungen:
		f["pruefstand_da"] = bool(f.pop("pruefstand"))
	entwurf = next((f for f in fassungen if f.zustand in ("Entwurf", "Fehler")), None)
	return {
		"werte": werte,
		"fassungen": fassungen,
		"entwurf": frappe.get_doc("TC KI Anweisung", entwurf.name).as_dict() if entwurf else None,
		"darf_pflegen": _darf_pflegen(),
		"optionen": {
			f: (frappe.get_meta("TC KI Einstellungen").get_field(f).options or "").split("\n") for f in ("anbieter", "berater", "aufwand")
		},
	}


@frappe.whitelist(methods=["POST"])
def ki_speichern(werte: str | dict) -> dict:
	"""Karten „Smart für alle Träger“, „Modell und Grenzen“, „Beratung und Aufwand“, „Schlüssel“: speichert die
	Maske; deren Hooks geben den Stand als Auftrag ans Produkt (plattform.py)."""
	_pflegen()
	werte = json.loads(werte) if isinstance(werte, str) else werte
	erlaubt = {"aktiv", "anbieter", "modell", "region", "fachquellen", "websuchen_je_tag", "kostenwarnung_an", "kostenwarnung",
	           "berater", "aufwand", "neuer_schluessel_smart", "neuer_schluessel_pruefstand"}
	fremd = set(werte) - erlaubt
	if fremd:
		frappe.throw(_("Unbekannte Felder: {0}").format(", ".join(sorted(fremd))))
	doc = frappe.get_single("TC KI Einstellungen")
	doc.update(werte)
	doc.save()
	return ki_einstellungen()


@frappe.whitelist(methods=["POST"])
def anweisung_entwurf(text: str, notiz: str | None = None, pruefstand: str | None = None) -> str:
	"""„Anweisungen an Smart“: Text, Notiz und Bericht des Prüfstands in den Entwurf (neu, falls keiner offen)."""
	_pflegen()
	from tc_backoffice import plattform

	name = frappe.db.get_value("TC KI Anweisung", {"zustand": ("in", ("Entwurf", "Fehler"))}, "name") or plattform.neue_fassung()
	doc = frappe.get_doc("TC KI Anweisung", name)
	doc.text = text
	doc.notiz = (notiz or "").strip()
	if pruefstand is not None:
		doc.pruefstand = pruefstand
	doc.save()
	return doc.name


@frappe.whitelist(methods=["POST"])
def anweisung_veroeffentlichen(text: str, notiz: str | None = None, pruefstand: str | None = None) -> str:
	"""„Neue Fassung veröffentlichen“: Entwurf speichern und veröffentlichen (Bericht des Prüfstands Pflicht)."""
	from tc_backoffice import plattform

	name = anweisung_entwurf(text, notiz, pruefstand)
	return plattform.veroeffentlichen(name)


# --- KI: Meldungen ------------------------------------------------------------------------


@frappe.whitelist()
def ki_meldungen() -> list:
	_lesen()
	return _rufen("GET", "/ki/meldungen") or []


@frappe.whitelist(methods=["POST"])
def ki_meldung_erledigen(id: str):
	_pflegen()
	return _rufen("POST", f"/ki/meldungen/{_kennung(id)}/erledigt", {})


# --- KI: Rückmeldungen --------------------------------------------------------------------


def _kennung(wert: str) -> str:
	import uuid

	try:
		return str(uuid.UUID(wert))
	except (ValueError, TypeError, AttributeError):
		frappe.throw(_("Ungültige Kennung."))


@frappe.whitelist()
def rueckmeldungen() -> dict:
	_lesen()
	return _rufen("GET", "/ki/rueckmeldungen") or {"eintraege": [], "gruppen": []}


@frappe.whitelist(methods=["POST"])
def rueckmeldung_speichern(id: str, version: int, zustand: str, prioritaet: int | None = None, ablehnungsgrund: str | None = None,
                           was_ist_neu: str | None = None, modul: str | None = None, groesse: str | None = None):
	"""Fenster einer Rückmeldung: Zustand, Grund der Ablehnung, Eintrag in „Was ist neu?“, Priorität, Bereich, Umfang."""
	_pflegen()
	if zustand not in RUECK_ZUSTAENDE:
		frappe.throw(_("Unbekannter Zustand."))
	if zustand == "ABGELEHNT" and ablehnungsgrund not in ABLEHNUNG:
		frappe.throw(_("Bitte wählen Sie den Grund der Ablehnung."))
	prio = int(prioritaet) if prioritaet not in (None, "", 0, "0") else None
	if prio is not None and not 1 <= prio <= 5:
		frappe.throw(_("Die Priorität liegt zwischen 1 und 5."))
	daten = {
		"version": int(version),
		"zustand": zustand,
		"prioritaet": prio,
		"ablehnungsgrund": ablehnungsgrund if zustand == "ABGELEHNT" else None,
		"was_ist_neu": (was_ist_neu or "").strip()[:500] or None,
		"modul": (modul or "").strip()[:80] or None,
		"groesse": groesse or None,
	}
	return _rufen("POST", f"/ki/rueckmeldungen/{_kennung(id)}/bearbeiten", daten)


@frappe.whitelist(methods=["POST"])
def rueckmeldung_loeschen(id: str, grund: str):
	"""„Löschen“ einer Rückmeldung, mit Grund (steht im Protokoll des Produkts)."""
	_pflegen()
	grund = (grund or "").strip()
	if len(grund) < 3 or len(grund) > 500:
		frappe.throw(_("Bitte geben Sie einen Grund mit 3 bis 500 Zeichen an."))
	return _rufen("POST", f"/ki/rueckmeldungen/{_kennung(id)}/loeschen", {"grund": grund})


@frappe.whitelist(methods=["POST"])
def rueckmeldungen_paket(ids: str | list) -> dict:
	"""„Als Paket ausgeben“: ausgewählte Rückmeldungen als JSON-Paket für die Weiterentwicklung."""
	_pflegen()
	ids = json.loads(ids) if isinstance(ids, str) else ids
	if not ids or len(ids) > 200:
		frappe.throw(_("Bitte wählen Sie 1 bis 200 Rückmeldungen."))
	return _rufen("POST", "/ki/rueckmeldungen/paket", {"ids": [_kennung(i) for i in ids]})


# --- Nutzung ------------------------------------------------------------------------------


@frappe.whitelist()
def nutzung() -> dict:
	"""Seite „Nutzung“: Zahlen je Träger aus dem täglichen Abgleich (aktive Konten und Standorte)."""
	_lesen()
	zeilen = frappe.get_all(
		"TC Mandantenstatus",
		fields=["name", "kunde", "traeger_name", "kurzname", "zustand", "paket", "mitarbeitende", "teilnehmende", "standorte_anzahl", "abgeglichen_am"],
		order_by="mitarbeitende desc",
	)
	for z in zeilen:
		z["traeger"] = z.traeger_name or (frappe.db.get_value("Customer", z.kunde, "customer_name") if z.kunde else None) or z.kurzname or z.name
	summe = {k: sum(int(z.get(k) or 0) for z in zeilen) for k in ("mitarbeitende", "teilnehmende", "standorte_anzahl")}
	summe["traeger"] = len(zeilen)
	return {"zeilen": zeilen, "summe": summe}


# --- Löschprobelauf -----------------------------------------------------------------------


@frappe.whitelist()
def loeschprobelauf() -> dict:
	"""„Probelauf starten“: Das Produkt zählt jetzt, was fällig wäre; gelöscht wird dabei nichts."""
	_lesen()
	return _rufen("GET", "/loeschprobelauf") or {"lauf_am": None, "tabellen": []}


# --- Betreiberkonten ----------------------------------------------------------------------


@frappe.whitelist()
def betreiber() -> dict:
	_lesen()
	return {"konten": _rufen("GET", "/betreiber") or [], "darf_pflegen": _darf_pflegen()}


@frappe.whitelist(methods=["POST"])
def betreiber_deaktivieren(id: str) -> dict:
	_pflegen()
	return _rufen("POST", f"/betreiber/{_kennung(id)}/deaktivieren", {})
