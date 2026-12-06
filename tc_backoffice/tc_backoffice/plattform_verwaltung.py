"""Seiten der Plattform-Steuerung in App Control: KI (Übersicht, Einstellungen, Meldungen, Rückmeldungen) und
Nutzung. Betreiberkonten regelt Frappe (Nutzer, Rollen), Träger entstehen über das CRM („Gewonnen“).

Wie in der Plattform: Gelesen wird bei jedem Öffnen live aus dem Produkt, nichts davon wird im Backoffice
gespeichert (Fragen und Antworten an Smart und Rückmeldungen gehören dem Produkt). Handlungen gehen
sofort ans Produkt und melden Erfolg oder Fehler gleich; jeder Aufruf steht im Schnittstellenprotokoll.
Die Einstellungen von Smart schreibt die Seite in „TC KI Einstellungen“ und „TC KI Anweisung“; von dort gehen
sie wie bisher als Auftrag ans Produkt (plattform.py).
"""

import json
import re

import frappe
from frappe import _

from tc_backoffice import produkt
from tc_backoffice.produkt import ProduktFehler

# Lesen: wie „operator.view“; Handlungen an Smart: Technik
LESEN = ("System Manager", "TC Technik", "TC Onboarding Support", "TC Geschäftsführung")
PFLEGEN = ("System Manager", "TC Technik")
FEHLERTEXT = {
	"stand_veraltet": "Jemand hat die Rückmeldung inzwischen geändert. Die Liste ist neu geladen.",
	# Wie die Plattform bei einem nicht erlaubten Wechsel des Zustands (invalid_state)
	"falscher_zustand": "Das war bereits erledigt.",
}
# Rückmeldungen wie in der Plattform (rueckmeldung/betreiber.ts): Zustände, die man setzen kann, Gründe, Umfang, Bereich
RUECK_ZUSTAENDE = ("NEU", "ANGENOMMEN", "ERLEDIGT", "ABGELEHNT")
ABLEHNUNG = ("nicht_umsetzbar", "doppelt", "kein_fehler", "sonstiges")
GROESSEN = ("klein", "mittel", "gross")
BEREICH = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")


def _lesen():
	frappe.only_for(LESEN)


def _pflegen():
	frappe.only_for(PFLEGEN)


class ProduktNichtVerbunden(frappe.ValidationError):
	"""Das Produkt ist nicht angebunden; die Seite zeigt den Grund an ihrer Stelle."""


def _nicht_verbunden(grund: str):
	frappe.throw(grund, ProduktNichtVerbunden, title=_("Produkt nicht verbunden"))


def _rufen(methode: str, pfad: str, daten: dict | None = None):
	if grund := produkt.nicht_verbunden():
		_nicht_verbunden(grund)
	try:
		return produkt.aufruf(methode, pfad, daten)[1]
	except ProduktFehler as e:
		from tc_backoffice.plattform import KI_FEHLERTEXTE

		if grund := produkt.nicht_verbunden(e):
			_nicht_verbunden(grund)

		bekannt = FEHLERTEXT.get(e.kennung) or KI_FEHLERTEXTE.get(e.kennung)
		text = _(bekannt) if bekannt else _("Das Produkt hat abgelehnt: {0}").format(e.meldung or e.kennung)
		frappe.throw(text, title=_("Nicht ausgeführt"))


def _darf_pflegen() -> bool:
	return bool(set(frappe.get_roles()) & set(PFLEGEN))


# --- KI: Übersicht ------------------------------------------------------------------------


@frappe.whitelist()
def ki_uebersicht() -> dict:
	"""Reiter „Übersicht“: Anfragen und Kosten des Monats, Träger mit Nutzung, Websuchen, Tabelle je Träger, Verlauf."""
	_lesen()
	daten = _rufen("GET", "/ki/nutzung") or {}
	status = {m.name: m for m in frappe.get_all("TC Mandantenstatus", fields=["name", "paket", "kunde"])}
	for z in daten.get("je_traeger") or []:
		m = status.get(z.get("kundennummer")) or {}
		z["paket"] = z.get("paket") or m.get("paket")
		z["kunde"] = m.get("kunde")  # Träger stehen als Kunde im ERP (Trägerakte gibt es in App Control nicht mehr)
	return daten


# --- KI: Einstellungen --------------------------------------------------------------------

KI_FELDER = ("aktiv", "anbieter", "modell", "region", "fachquellen", "websuchen_je_tag", "kostenwarnung_an", "kostenwarnung",
             "waehrung", "berater", "aufwand", "schluessel_hinweis", "pruefstand_hinweis", "uebergabe", "stand",
             "abgeglichen_am", "letzter_fehler", "modelle", "aktuelle_fassung", "aktueller_text", "modellwechsel",
             "modellwechsel_teurer")


@frappe.whitelist()
def ki_einstellungen() -> dict:
	"""Reiter „Einstellungen“: Werte aus „TC KI Einstellungen“ und alle Fassungen der Anweisungen."""
	_lesen()
	# Wie die Plattform: beim Öffnen den Stand des Produkts lesen (Schalter, Werte, Text und Fassungen).
	from tc_backoffice import plattform

	plattform.abholen("ki")
	plattform.abholen("anweisungen")
	nicht_verbunden = frappe.flags.tc_nicht_verbunden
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
		"nicht_verbunden": nicht_verbunden,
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


@frappe.whitelist()
def ki_uebergabe() -> dict:
	"""Stand der letzten Änderung an Smart, solange sie ans Produkt geht (die Seite fragt nach, bis sie dort ist)."""
	_lesen()
	felder = ("uebergabe", "letzter_fehler", "modellwechsel", "modellwechsel_teurer")
	return {f: frappe.db.get_single_value("TC KI Einstellungen", f) for f in felder}


@frappe.whitelist(methods=["POST"])
def pruefstand_pruefen(bericht: str) -> dict:
	"""„Bericht des Prüfstands wählen“: das Produkt bewertet den Bericht, gespeichert und veröffentlicht wird nichts."""
	_pflegen()
	from tc_backoffice import plattform

	return plattform.pruefstand_auswerten(bericht)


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
	"""Liste und Gruppen aus dem Produkt; dazu die Einträge von „Was ist neu?“ für das Fenster (nur mit Leserecht)."""
	_lesen()
	daten = _rufen("GET", "/ki/rueckmeldungen") or {"eintraege": [], "gruppen": []}
	daten["darf_pflegen"] = _darf_pflegen()
	daten["neuigkeiten"] = (
		frappe.get_all("TC Neuigkeit", filters={"stand_im_produkt": ["is", "set"]}, fields=["name", "titel"], order_by="creation desc")
		if frappe.has_permission("TC Neuigkeit", "read")
		else []
	)
	return daten


@frappe.whitelist(methods=["POST"])
def rueckmeldung_speichern(id: str, version: int, zustand: str, prioritaet: int | None = None, ablehnungsgrund: str | None = None,
                           was_ist_neu: str | None = None, modul: str | None = None, groesse: str | None = None):
	"""Fenster einer Rückmeldung: Zustand, Grund der Ablehnung, Eintrag in „Was ist neu?“ (nur bei Erledigt), Priorität 1–3,
	Bereich, Umfang. Welcher Wechsel des Zustands erlaubt ist, prüft das Produkt."""
	_pflegen()
	if zustand not in RUECK_ZUSTAENDE:
		frappe.throw(_("Unbekannter Zustand."))
	if zustand == "ABGELEHNT" and ablehnungsgrund not in ABLEHNUNG:
		frappe.throw(_("Bitte wählen Sie den Grund der Ablehnung."))
	prio = int(prioritaet) if prioritaet not in (None, "", 0, "0") else None
	if prio is not None and not 1 <= prio <= 3:
		frappe.throw(_("Die Priorität liegt zwischen 1 und 3."))
	modul = (modul or "").strip().lower() or None
	if modul and not BEREICH.match(modul):
		frappe.throw(_("Der Bereich besteht aus kleinen Buchstaben, Ziffern, - und _ (höchstens 40 Zeichen)."))
	if groesse and groesse not in GROESSEN:
		frappe.throw(_("Unbekannter Umfang."))
	neu = (was_ist_neu or "").strip() or None if zustand == "ERLEDIGT" else None
	if neu and not frappe.db.exists("TC Neuigkeit", neu):
		frappe.throw(_("Diesen Eintrag in „Was ist neu?“ gibt es nicht."))
	daten = {
		"version": int(version),
		"zustand": zustand,
		"prioritaet": prio,
		"ablehnungsgrund": ablehnungsgrund if zustand == "ABGELEHNT" else None,
		"was_ist_neu": neu,
		"modul": modul,
		"groesse": groesse or None,
	}
	return _rufen("POST", f"/ki/rueckmeldungen/{_kennung(id)}/bearbeiten", daten)


@frappe.whitelist(methods=["POST"])
def rueckmeldung_loeschen(id: str, version: int):
	"""„Löschen“ einer Rückmeldung nach Bestätigung; im Protokoll des Produkts bleiben nur Art und Zustand."""
	_pflegen()
	return _rufen("POST", f"/ki/rueckmeldungen/{_kennung(id)}/loeschen", {"version": int(version)})


@frappe.whitelist(methods=["POST"])
def rueckmeldungen_paket(ids: str | list) -> dict:
	"""„Als Paket ausgeben“: ausgewählte Rückmeldungen als Auftrag in Markdown zum Herunterladen."""
	_pflegen()
	ids = json.loads(ids) if isinstance(ids, str) else ids
	if not ids or len(ids) > 200:
		frappe.throw(_("Bitte wählen Sie 1 bis 200 Rückmeldungen."))
	return _rufen("POST", "/ki/rueckmeldungen/paket", {"ids": [_kennung(i) for i in dict.fromkeys(ids)]})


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
		z["traeger"] = z.traeger_name or (frappe.db.get_value("Customer", z.kunde, "customer_name") if z.kunde else None) or z.kurzname or _("Unbekannter Träger")
	summe = {k: sum(int(z.get(k) or 0) for z in zeilen) for k in ("mitarbeitende", "teilnehmende", "standorte_anzahl")}
	summe["traeger"] = len(zeilen)
	return {"zeilen": zeilen, "summe": summe}

