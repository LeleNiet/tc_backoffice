"""BO-05: Regeln im Vertrieb (Frappe CRM). Plan, Abschnitt „1. Vertrieb: Lead bis Vertrag“.

- Pflichtfelder je Stufe: Ein Lead oder Deal lässt sich ohne sie nicht in die Stufe schalten.
- Kein offener Deal ohne nächsten Schritt mit Datum.
- Preisrechner: Teilnehmer × UE je Teilnehmer und Monat × Preis der Preisliste, im Jahresvertrag mit Nachlass.
- Dublettenprüfung und Zuweisung reihum für neue Leads, Aufgaben je Stufe.
"""

import re
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from tc_backoffice import bundesland
from tc_backoffice.einrichtung.grunddaten import PAKET_ARTIKEL, PREISLISTE
from tc_backoffice.einrichtung.vertrieb import DEAL_STUFEN, LEAD_STUFEN, STUFEN, kanban_spalten

QUALI = ["tc_teilnehmer_ca", "tc_azav_pilot", "tc_entscheider", "tc_zeitrahmen"]
LEAD_PFLICHT = {
	"Neu": ["organization", "first_name", "tc_ansprechpartner_funktion", "source", "tc_einwilligung_email", "tc_standorte"],
	"Nicht erreicht": ["organization", "first_name"],
}
LEAD_PFLICHT["Qualifiziert"] = LEAD_PFLICHT["Neu"] + QUALI

TERMIN = ["tc_termin", "tc_termin_art", "tc_erwartung"]
DEMO = ["tc_einwaende", "tc_wettbewerber", "tc_entscheidungsweg"]
VERTRAG = [
	"tc_paket",
	"tc_laufzeit",
	"tc_rechnungsempfaenger",
	"tc_unterzeichner_name",
	"tc_unterzeichner_funktion",
	"tc_unterzeichner_email",
	"tc_vertretung_geprueft",
	"tc_einrichtung_name",
	"tc_einrichtung_email",
	"tc_startdatum",
	"tc_zahlungsweg",
	"tc_kurzname",
]
# Entscheidung 5.12.2026: Die Anschrift des Trägers ist Pflicht, bevor der Vertrag rausgeht. Sie wird mit „Gewonnen“ die
# Rechnungsanschrift des Kunden; ohne sie besteht die E-Rechnung die Formatprüfung nicht. Schon ab „Vertrag“, damit
# „Gewonnen“ nach der Unterschrift (Documenso) nie an einer fehlenden Anschrift scheitert.
ANSCHRIFT = ["tc_strasse", "tc_plz", "tc_ort"]
DEAL_PFLICHT = {
	"Termin": TERMIN,
	"Demo": TERMIN + DEMO,
	"Vertrag": TERMIN + DEMO + VERTRAG + ANSCHRIFT,
	"Gewonnen": TERMIN + DEMO + VERTRAG + ANSCHRIFT,
	"Verloren": ["lost_reason", "tc_wiedervorlage"],
}
ABGESCHLOSSEN = ("Gewonnen", "Verloren")
# Regeln des Produkts für die Anlage des Trägers (platform.ts, master_data/profile.ts). Hier schon am Deal geprüft,
# damit ein Fehler nicht erst nach „Gewonnen“ aus dem Produkt zurückkommt.
KURZNAME = re.compile(r"^[a-z0-9][a-z0-9-]{2,39}$")
STRASSE = re.compile(r"[^\W\d_].*\d")
PLZ = re.compile(r"^[0-9]{5}$")
RUFNUMMER = re.compile(r"^\+?[0-9][0-9 ()/-]{5,}$")
REGISTERGERICHT = re.compile(r"^Amtsgericht \S")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ANSCHRIFT_LAENGEN = {
	"tc_strasse": 200, "tc_ort": 200, "tc_traeger_email": 254, "tc_telefon": 50,
	"tc_rechtsform": 100, "tc_vertretungsberechtigt": 1000, "tc_registergericht": 100, "tc_registernummer": 50,
}
SPANNE = Decimal("0.25")  # Vorschlag: niedrig und hoch ±25 % um den erwarteten Monatswert


def _fehlende(doc, felder):
	return [doc.meta.get_label(f) for f in felder if doc.meta.has_field(f) and not doc.get(f)]


def _stufe(doc, stufen):
	"""Es gibt nur die eigenen Stufen. Eine fremde Stufe hätte keine Pflichtfelder und löste nichts aus."""
	namen = [s[0] for s in stufen]
	if doc.get("status") in namen or not (doc.is_new() or doc.has_value_changed("status")):
		return
	frappe.throw(
		_("Die Stufe „{0}“ gibt es im Vertrieb nicht. Möglich sind: {1}").format(doc.get("status"), ", ".join(namen)),
		title=_("Stufe"),
	)


def _pflicht(doc, regeln):
	stufe = doc.get("status")
	if stufe not in regeln or not (doc.is_new() or doc.has_value_changed("status")):
		return
	fehlend = _fehlende(doc, regeln[stufe])
	if fehlend:
		frappe.throw(_("Für die Stufe „{0}“ fehlen: {1}").format(stufe, ", ".join(fehlend)), title=_("Pflichtfelder"))


def ansicht_vor_speichern(doc, method=None):
	"""CRM View Settings.before_save: Die Pipeline zeigt genau die eigenen Stufen, jede in ihrer Farbe.
	Sonst färbt die CRM-Oberfläche die Spalten der Reihe nach, und „Gewonnen“ steht rot da."""
	if doc.get("type") != "kanban" or doc.get("dt") not in STUFEN or (doc.get("column_field") or "status") != "status":
		return
	doc.kanban_columns = frappe.as_json(kanban_spalten(doc.dt, frappe.parse_json(doc.kanban_columns or "[]")), indent=None)


# --- Lead ---------------------------------------------------------------------------------


def lead_vor_anlage(doc, method=None):
	_einwilligung(doc)
	if frappe.session.user == "Guest" and not doc.source and frappe.db.exists("CRM Lead Source", "Webformular"):
		doc.source = "Webformular"
	doubletten = moegliche_dubletten(doc.get("email"), doc.get("organization"))
	if not doubletten:
		return
	if frappe.session.user == "Guest":
		doc.flags.tc_dubletten = doubletten
		return
	if doc.get("email") and any(d["grund"] == "E-Mail" for d in doubletten):
		frappe.throw(
			_("Zu dieser E-Mail gibt es schon: {0}").format(", ".join(d["name"] for d in doubletten)),
			frappe.DuplicateEntryError,
			title=_("Dublette"),
		)
	frappe.msgprint(_("Möglicherweise schon vorhanden: {0}").format(", ".join(d["name"] for d in doubletten)), alert=True)


def _einwilligung(doc):
	"""Das Webformular liefert einen Haken, das Feld kennt „Ja“ und „Nein“ (leer: noch nicht gefragt)."""
	wert = doc.get("tc_einwilligung_email")
	if wert in (1, "1", True):
		doc.tc_einwilligung_email = "Ja"
	elif wert in (0, "0", False):
		doc.tc_einwilligung_email = ""


def lead_pruefen(doc, method=None):
	_stufe(doc, LEAD_STUFEN)
	_pflicht(doc, LEAD_PFLICHT)


def lead_nach_anlage(doc, method=None):
	if doc.flags.get("tc_dubletten"):
		doc.add_comment("Comment", _("Mögliche Dublette von {0}").format(", ".join(d["name"] for d in doc.flags.tc_dubletten)))
	if not doc.get("lead_owner"):
		person = naechste_sdr()
		if person:
			doc.db_set("lead_owner", person)


def lead_geaendert(doc, method=None):
	if doc.has_value_changed("status") and doc.status == "Nicht erreicht":
		aufgabe(doc, _("Erneut anrufen"), add_days(nowdate(), 2), doc.get("lead_owner"))


def moegliche_dubletten(email: str | None, organisation: str | None) -> list[dict]:
	treffer = []
	for doctype in ("CRM Lead", "CRM Deal"):
		if email:
			for name in frappe.get_all(doctype, filters={"email": email.strip()}, pluck="name"):
				treffer.append({"name": name, "grund": "E-Mail"})
	if organisation:
		for name in frappe.get_all("CRM Lead", filters={"organization": organisation.strip(), "converted": 0}, pluck="name"):
			if not any(t["name"] == name for t in treffer):
				treffer.append({"name": name, "grund": "Träger"})
	return treffer


def naechste_sdr() -> str | None:
	"""Nächste Person mit Rolle „TC SDR“ reihum (alphabetisch, Zeiger in den Standardwerten)."""
	personen = sorted(
		set(
			frappe.get_all(
				"Has Role", filters={"role": "TC SDR", "parenttype": "User", "parent": ["!=", "Administrator"]}, pluck="parent"
			)
		)
	)
	personen = [p for p in personen if frappe.db.get_value("User", p, "enabled")]
	if not personen:
		return None
	letzte = frappe.db.get_default("tc_letzte_lead_zuweisung")
	naechste = personen[0]
	if letzte in personen:
		naechste = personen[(personen.index(letzte) + 1) % len(personen)]
	frappe.db.set_default("tc_letzte_lead_zuweisung", naechste)
	return naechste


# --- Deal ---------------------------------------------------------------------------------


def deal_pruefen(doc, method=None):
	_vorbelegen(doc)
	_produktangaben(doc)
	bundesland.deal_setzen(doc)
	_stufe(doc, DEAL_STUFEN)
	_pflicht(doc, DEAL_PFLICHT)
	if doc.get("status") == "Vertrag" or doc.get("status") == "Gewonnen":
		if doc.has_value_changed("status") and not doc.get("tc_vertretung_geprueft"):
			frappe.throw(_("Ohne geprüfte Vertretungsbefugnis geht kein Vertrag raus."))
	if not doc.is_new() and doc.get("status") not in ABGESCHLOSSEN:
		if not doc.get("next_step") or not doc.get("tc_naechster_schritt_datum"):
			frappe.throw(_("Kein Deal ohne nächsten Schritt mit Datum."), title=_("Nächster Schritt"))
	if doc.get("tc_paket"):
		doc.update(
			preisrechner(doc.tc_paket, doc.get("tc_laufzeit") or "Monat", doc.get("tc_teilnehmer") or 0, doc.get("tc_ue_je_teilnehmer") or 0)
		)


def deal_geaendert(doc, method=None):
	if not doc.has_value_changed("status"):
		return
	if doc.status == "Termin":
		aufgabe(doc, _("Vorbereitung"), getdate(doc.get("tc_termin")) if doc.get("tc_termin") else nowdate(), doc.get("deal_owner"))
	elif doc.status == "Demo":
		aufgabe(doc, _("Nachfassen"), doc.get("tc_naechster_schritt_datum") or add_days(nowdate(), 3), doc.get("deal_owner"))
	elif doc.status == "Verloren":
		aufgabe(doc, _("Wiedervorlage"), doc.get("tc_wiedervorlage"), doc.get("deal_owner"))
	elif doc.status == "Gewonnen":
		from tc_backoffice.produkt import gewonnen

		gewonnen(doc)
		onboarding_projekt(doc)


def _produktangaben(doc):
	"""Kurzname, Anschrift und Rechtliches in der Form, die das Produkt bei der Anlage des Trägers verlangt."""
	kurz = (doc.get("tc_kurzname") or "").strip().lower()
	if kurz != (doc.get("tc_kurzname") or ""):
		doc.tc_kurzname = kurz
	if kurz and not KURZNAME.match(kurz):
		frappe.throw(
			_("Kurzname im Produkt: 3 bis 40 Zeichen, nur Kleinbuchstaben, Ziffern und Bindestrich, am Anfang kein Bindestrich."),
			title=_("Kurzname"),
		)
	for feld, laenge in ANSCHRIFT_LAENGEN.items():
		wert = (doc.get(feld) or "").strip()
		if wert != (doc.get(feld) or ""):
			doc.set(feld, wert)
		if len(wert) > laenge:
			frappe.throw(_("{0}: höchstens {1} Zeichen.").format(doc.meta.get_label(feld), laenge))
	plz = (doc.get("tc_plz") or "").strip()
	if plz != (doc.get("tc_plz") or ""):
		doc.tc_plz = plz
	if doc.get("tc_strasse") and not STRASSE.search(doc.tc_strasse):
		frappe.throw(_("Straße und Hausnummer: Bitte mit Hausnummer eintragen."))
	if plz and not PLZ.match(plz):
		frappe.throw(_("PLZ: genau fünf Ziffern."))
	if doc.get("tc_traeger_email") and not EMAIL.match(doc.tc_traeger_email):
		frappe.throw(_("E-Mail-Adresse des Trägers: Bitte eine gültige Adresse eintragen."))
	if doc.get("tc_telefon") and not RUFNUMMER.match(doc.tc_telefon):
		frappe.throw(_("Telefon: nur Ziffern, Leerzeichen, Klammern, Schrägstrich und Bindestrich, vorn ein Plus erlaubt."))
	if doc.get("tc_registergericht") and not REGISTERGERICHT.match(doc.tc_registergericht):
		frappe.throw(_("Registergericht: in der Form „Amtsgericht Ort“."))
	anschrift = [doc.get(f) for f in ("tc_strasse", "tc_plz", "tc_ort")]
	rest = [doc.get(f) for f in ("tc_traeger_email", "tc_telefon", "tc_rechtsform", "tc_vertretungsberechtigt", "tc_registergericht", "tc_registernummer")]
	if (any(anschrift) or any(rest)) and not all(anschrift):
		frappe.throw(_("Anschrift des Trägers: Straße und Hausnummer, PLZ und Ort gehören zusammen. Bitte alle drei eintragen oder alle Angaben leer lassen."))


def _vorbelegen(doc):
	"""Person für die Einrichtung: vorbelegt mit dem Unterzeichner."""
	if not doc.get("tc_einrichtung_name") and doc.get("tc_unterzeichner_name"):
		doc.tc_einrichtung_name = doc.tc_unterzeichner_name
	if not doc.get("tc_einrichtung_email") and doc.get("tc_unterzeichner_email"):
		doc.tc_einrichtung_email = doc.tc_unterzeichner_email


@frappe.whitelist()
def preisrechner(paket: str, laufzeit: str = "Monat", teilnehmer: int = 0, ue_je_teilnehmer: float = 0) -> dict:
	"""Monatswert der UE netto, Cent-genau; beim Jahresvertrag mit dem Nachlass aus den Einstellungen."""
	artikel = PAKET_ARTIKEL.get((paket or "").lower())
	if not artikel:
		frappe.throw(_("Unbekanntes Paket: {0}").format(paket))
	preis = _dez(frappe.db.get_value("Item Price", {"item_code": artikel, "price_list": PREISLISTE}, "price_list_rate"))
	nachlass = _dez(frappe.db.get_single_value("TC Einstellungen", "jahresvertrag_nachlass")) if laufzeit == "Jahr" else Decimal(0)
	wert = _cent(Decimal(int(flt(teilnehmer))) * _dez(ue_je_teilnehmer) * preis * (100 - nachlass) / 100)
	return {
		"tc_preis_ue": float(preis),
		"tc_monatswert": float(wert),
		"tc_monatswert_niedrig": float(_cent(wert * (1 - SPANNE))),
		"tc_monatswert_hoch": float(_cent(wert * (1 + SPANNE))),
	}


def _dez(wert) -> Decimal:
	"""Zahl mit zwei Nachkommastellen als Decimal (UE und Preise wie im Produkt)."""
	return _cent(Decimal(str(flt(wert))))


def _cent(wert: Decimal) -> Decimal:
	return wert.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# --- Aufgaben und Onboarding ------------------------------------------------------------------


def aufgabe(doc, titel: str, faellig, person: str | None):
	if not frappe.db.exists("DocType", "CRM Task"):
		return
	frappe.get_doc(
		{
			"doctype": "CRM Task",
			"title": titel,
			"status": "Todo",
			"priority": "Medium",
			"due_date": f"{getdate(faellig)} 09:00:00" if faellig else None,
			"assigned_to": person,
			"reference_doctype": doc.doctype,
			"reference_docname": doc.name,
		}
	).insert(ignore_permissions=True)


def onboarding_projekt(doc):
	vorlage = "Onboarding Datenübernahme" if doc.get("tc_datenuebernahme") else "Onboarding Start leer"
	name = f"Onboarding {doc.get('organization') or doc.name}"
	if frappe.db.exists("Project", {"project_name": name}) or not frappe.db.exists("Project Template", vorlage):
		return
	frappe.get_doc(
		{
			"doctype": "Project",
			"project_name": name,
			"project_template": vorlage,
			"expected_start_date": doc.get("tc_startdatum") or nowdate(),
			"notes": _("Aus Deal {0}").format(doc.name),
		}
	).insert(ignore_permissions=True)
