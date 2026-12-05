"""BO-05: Einrichtung von Vertrieb (Frappe CRM), Onboarding (Projektvorlagen) und Support (Helpdesk).

Die Regeln selbst (Pflichtfelder je Stufe, Preisrechner, Dubletten, Zuweisung) stehen in
tc_backoffice/vertrieb.py und tc_backoffice/support.py.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from tc_backoffice import bundesland

# Stufen im Vertrieb (Plan, 1. Vertrieb; gekürzt nach Vorgabe vom 5.12.2026: „Angebot“ entfällt, weil die
# Preise in der Preisliste stehen). Lead-Stufen im Lead, ab „Termin“ ein Deal. Es gibt nur diese Stufen:
# Die englischen Standardstufen von Frappe CRM werden entfernt, sonst ließen sich die Pflichtfelder umgehen.
# „Aussortiert“ schließt einen Lead ab (mit Grund), wie „Verloren“ den Deal.
# Farben nach der Bedeutung der Stufe: grau = Anfang, blau = in Arbeit, orange = wartet, grün = gut, rot = beendet.
LEAD_STUFEN = [
	("Neu", "Open", "gray"),
	("Nicht erreicht", "On Hold", "orange"),
	("Qualifiziert", "Ongoing", "green"),
	("Aussortiert", "Lost", "red"),
]
DEAL_STUFEN = [
	("Termin", "Open", "gray", 20),
	("Demo", "Ongoing", "blue", 40),
	("Vertrag", "Ongoing", "orange", 80),
	("Gewonnen", "Won", "green", 100),
	("Verloren", "Lost", "red", 0),
]
STUFEN = {"CRM Lead": LEAD_STUFEN, "CRM Deal": DEAL_STUFEN}
# Wohin Leads und Deals aus entfernten Stufen umziehen. „Won“ wird nicht „Gewonnen“: Nur der Wechsel auf
# „Gewonnen“ prüft die Pflichtfelder und legt Kunde, Abo und Mandant an, den holt der Vertrieb nach.
LEAD_UMZUG = {
	"New": "Neu",
	"Contacted": "Neu",
	"Nurture": "Nicht erreicht",
	"Qualified": "Qualifiziert",
	"Converted": "Qualifiziert",
	"Unqualified": "Aussortiert",
	"Junk": "Aussortiert",
}
DEAL_UMZUG = {
	"Qualification": "Termin",
	"Demo/Making": "Demo",
	"Proposal/Quotation": "Demo",
	"Negotiation": "Demo",
	"Angebot": "Demo",
	"Ready to Close": "Vertrag",
	"Won": "Vertrag",
	"Lost": "Verloren",
}
QUELLEN = ["Webformular", "Empfehlung", "Messe", "Telefon", "E-Mail", "Bestandskunde AZAV Pilot"]
VERLUSTGRUENDE = ["Preis", "Funktionsumfang", "Wettbewerber", "Kein Bedarf", "Zeitpunkt", "Keine Rückmeldung"]
TICKETARTEN = [
	("Frage", "Frage zur Bedienung oder zum Vertrag"),
	("Fehler", "Fehler im Produkt: Mandant, Schritte, erwartetes Ergebnis; nie Daten von Teilnehmenden"),
	("Rechnung", "Frage oder Einwand zu einer Rechnung"),
	("Wunsch", "Wunsch nach einer neuen Funktion"),
	("Kündigung", "Kündigung oder Frage zur Laufzeit"),
]

PAKETE = "\nbasic\npremium\nultra"
# Rechtsformen wie in der Plattform (client/platform/logic.ts, LEGAL_FORMS)
RECHTSFORMEN = "\nGmbH\ngGmbH\ne. V.\nUG (haftungsbeschränkt)\nGmbH & Co. KG\nEinzelunternehmen\nAndere"
QUALI = [
	dict(fieldname="tc_ansprechpartner_funktion", label="Funktion des Ansprechpartners", fieldtype="Data"),
	dict(fieldname="tc_standorte", label="Zahl der Standorte", fieldtype="Int"),
	# Ja oder Nein muss feststehen (Pflichtfeld des Plans); leer heißt: noch nicht gefragt
	dict(fieldname="tc_einwilligung_email", label="Einwilligung E-Mail", fieldtype="Select", options="\nJa\nNein"),
	dict(fieldname="tc_teilnehmer_ca", label="Teilnehmer (ungefähr)", fieldtype="Int"),
	dict(fieldname="tc_azav_pilot", label="Heute AZAV Pilot", fieldtype="Select", options="\nJa\nNein"),
	dict(fieldname="tc_entscheider", label="Entscheider", fieldtype="Data"),
	dict(fieldname="tc_zeitrahmen", label="Zeitrahmen", fieldtype="Data"),
]
DEAL = QUALI + [
	dict(fieldname="tc_termin_abschnitt", label="Termin und Demo", fieldtype="Section Break"),
	dict(fieldname="tc_termin", label="Termin", fieldtype="Datetime"),
	dict(fieldname="tc_termin_art", label="Teams oder vor Ort", fieldtype="Select", options="\nTeams\nVor Ort"),
	dict(fieldname="tc_erwartung", label="Erwartung des Kunden", fieldtype="Small Text"),
	dict(fieldname="tc_einwaende", label="Einwände", fieldtype="Small Text"),
	dict(fieldname="tc_wettbewerber", label="Wettbewerber", fieldtype="Data"),
	dict(fieldname="tc_entscheidungsweg", label="Entscheidungsweg", fieldtype="Small Text"),
	dict(fieldname="tc_naechster_schritt_datum", label="Datum nächster Schritt", fieldtype="Date"),
	dict(fieldname="tc_preis_abschnitt", label="Preisrechner", fieldtype="Section Break"),
	dict(fieldname="tc_paket", label="Paket", fieldtype="Select", options=PAKETE),
	dict(fieldname="tc_laufzeit", label="Laufzeit", fieldtype="Select", options="\nMonat\nJahr"),
	dict(fieldname="tc_teilnehmer", label="Teilnehmer", fieldtype="Int"),
	dict(fieldname="tc_ue_je_teilnehmer", label="UE je Teilnehmer und Monat", fieldtype="Float", precision="2"),
	dict(fieldname="tc_preis_ue", label="Preis je UE (netto)", fieldtype="Currency", read_only=1),
	dict(fieldname="tc_monatswert", label="Monatswert UE (netto)", fieldtype="Currency", read_only=1),
	dict(fieldname="tc_monatswert_niedrig", label="Spanne niedrig (−25 %)", fieldtype="Currency", read_only=1),
	dict(fieldname="tc_monatswert_hoch", label="Spanne hoch (+25 %)", fieldtype="Currency", read_only=1),
	dict(fieldname="tc_vertrag_abschnitt", label="Vertrag", fieldtype="Section Break"),
	dict(fieldname="tc_rechnungsempfaenger", label="Rechnungsempfänger", fieldtype="Select", options="\nZentral\nJe Standort"),
	dict(fieldname="tc_datenuebernahme", label="Datenübernahme aus AZAV Pilot", fieldtype="Check"),
	dict(fieldname="tc_unterzeichner_name", label="Unterzeichner Name", fieldtype="Data"),
	dict(fieldname="tc_unterzeichner_funktion", label="Unterzeichner Funktion", fieldtype="Data"),
	dict(fieldname="tc_unterzeichner_email", label="Unterzeichner E-Mail", fieldtype="Data", options="Email"),
	dict(fieldname="tc_vertretung_geprueft", label="Vertretungsbefugnis im Register geprüft", fieldtype="Check"),
	dict(fieldname="tc_einrichtung_name", label="Person für die Einrichtung", fieldtype="Data"),
	dict(fieldname="tc_einrichtung_email", label="E-Mail für die Einrichtung", fieldtype="Data", options="Email"),
	dict(fieldname="tc_startdatum", label="Startdatum", fieldtype="Date"),
	dict(fieldname="tc_zahlungsweg", label="Zahlungsweg", fieldtype="Select", options="\nÜberweisung\nLastschrift"),
	dict(fieldname="tc_kurzname", label="Kurzname im Produkt", fieldtype="Data"),
	dict(fieldname="tc_weg", label="Weg", fieldtype="Select", options="\nAZAV Pilot"),
	dict(fieldname="tc_wiedervorlage", label="Wiedervorlage", fieldtype="Date"),
	# Anschrift und Rechtliches des Trägers: Namen und Reihenfolge wie die Schritte im Fenster „Träger anlegen“
	# der Plattform (TraegerAnlegenFenster.tsx, texte-anlage.ts). Optional; gehen bei „Gewonnen“ ans Produkt.
	dict(fieldname="tc_anschrift_abschnitt", label="Anschrift", fieldtype="Section Break"),
	dict(fieldname="tc_strasse", label="Straße und Hausnummer", fieldtype="Data"),
	dict(fieldname="tc_plz", label="PLZ", fieldtype="Data"),
	dict(fieldname="tc_ort", label="Ort", fieldtype="Data"),
	dict(fieldname="tc_traeger_email", label="E-Mail-Adresse des Trägers", fieldtype="Data"),
	dict(fieldname="tc_telefon", label="Telefon", fieldtype="Data"),
	dict(fieldname="tc_rechtliches_abschnitt", label="Rechtliches", fieldtype="Section Break"),
	dict(fieldname="tc_rechtsform", label="Rechtsform", fieldtype="Select", options=RECHTSFORMEN),
	dict(fieldname="tc_vertretungsberechtigt", label="Vertretungsberechtigt", fieldtype="Small Text"),
	dict(fieldname="tc_registergericht", label="Registergericht", fieldtype="Data"),
	dict(fieldname="tc_registernummer", label="Registernummer", fieldtype="Data"),
	# Bundesland zur Auswertung im Vertrieb. Entscheidung 6.12.2026: kein Feld in der Anschrift, niemand sucht es
	# heraus. Es wird aus der PLZ gesetzt (bundesland.py) und steht deshalb in keiner Maske des CRM.
	dict(fieldname="tc_auswertung_abschnitt", label="Auswertung", fieldtype="Section Break", collapsible=1),
	dict(
		fieldname="tc_bundesland",
		label="Bundesland",
		fieldtype="Select",
		options="\n" + "\n".join(bundesland.laender()),
		read_only=1,
		description="Wird automatisch aus der PLZ gesetzt.",
	),
]
TICKET = [
	dict(fieldname="tc_mandant", label="Mandant (Kurzname)", fieldtype="Data", insert_after="ticket_type"),
	dict(fieldname="tc_schritte", label="Schritte", fieldtype="Small Text", insert_after="tc_mandant"),
	dict(fieldname="tc_erwartet", label="Erwartetes Ergebnis", fieldtype="Small Text", insert_after="tc_schritte"),
]

# Masken der CRM-Oberfläche (/crm): Sie zeigt nur Felder, die in ihren Layouts stehen. Ohne diese
# Abschnitte ließen sich die Pflichtfelder der Stufen dort nicht ausfüllen. (DocType, Art): Abschnitte.
_TERMIN = ["tc_termin", "tc_termin_art", "tc_erwartung"]
MASKEN = {
	("CRM Lead", "Quick Entry"): [
		("tc_lead_section", "Angaben zum Lead", ["source", "tc_ansprechpartner_funktion", "tc_standorte", "tc_einwilligung_email"]),
	],
	("CRM Lead", "Side Panel"): [
		("tc_qualifizierung_section", "Qualifizierung", [f["fieldname"] for f in QUALI]),
	],
	("CRM Deal", "Quick Entry"): [("tc_termin_section", "Termin", _TERMIN)],
	# Dialog „In Deal umwandeln“: Der neue Deal beginnt in der Stufe „Termin“
	("CRM Deal", "Required Fields"): [("tc_termin_section", "Termin", _TERMIN)],
	("CRM Deal", "Side Panel"): [
		(
			"tc_termin_section",
			"Termin und Demo",
			[*_TERMIN, "tc_einwaende", "tc_wettbewerber", "tc_entscheidungsweg", "tc_naechster_schritt_datum"],
		),
		(
			"tc_preis_section",
			"Preisrechner",
			["tc_paket", "tc_laufzeit", "tc_teilnehmer", "tc_ue_je_teilnehmer", "tc_preis_ue", "tc_monatswert", "tc_monatswert_niedrig", "tc_monatswert_hoch"],
		),
		(
			"tc_vertrag_section",
			"Vertrag",
			[
				"tc_rechnungsempfaenger",
				"tc_datenuebernahme",
				"tc_unterzeichner_name",
				"tc_unterzeichner_funktion",
				"tc_unterzeichner_email",
				"tc_vertretung_geprueft",
				"tc_einrichtung_name",
				"tc_einrichtung_email",
				"tc_startdatum",
				"tc_zahlungsweg",
				"tc_kurzname",
				"tc_weg",
				"tc_wiedervorlage",
			],
		),
		("tc_anschrift_section", "Anschrift", ["tc_strasse", "tc_plz", "tc_ort", "tc_traeger_email", "tc_telefon"]),
		("tc_rechtliches_section", "Rechtliches", ["tc_rechtsform", "tc_vertretungsberechtigt", "tc_registergericht", "tc_registernummer"]),
	],
}

# Karten der Pipeline: Titel und Felder je Karte (wie die Vorgabe von Frappe CRM, beim Deal mit Monatswert und
# nächstem Schritt statt Jahresumsatz)
KANBAN = {
	"CRM Lead": ("lead_name", ["organization", "email", "mobile_no", "_assign", "modified"]),
	"CRM Deal": ("organization", ["tc_monatswert", "next_step", "tc_naechster_schritt_datum", "_assign", "modified"]),
}

# Deutsche Texte, die der Übersetzung von Frappe CRM fehlen oder dort falsch geschrieben sind
UEBERSETZUNGEN = {
	"Probability": "Wahrscheinlichkeit",
	"Primary email": "E-Mail",
	"Primary mobile no": "Mobilnummer",
	"Primary phone": "Telefon",
	"Kanban settings": "Kanban-Einstellungen",
	"No Title": "Ohne Titel",
}

PROJEKTVORLAGEN = {
	"Onboarding Start leer": [
		"Einladung der Geschäftsführung prüfen",
		"Einrichtungsstrecke begleiten",
		"Schulung",
		"Erste UE erfasst",
		"Go-live: Projekt schließen, offene Punkte als Tickets",
	],
	"Onboarding Datenübernahme": [
		"Zugang zu AZAV Pilot vom Kunden",
		"Import",
		"Abgleich im Übernahmebuch",
		"Freigabe durch den Kunden",
		"Zugang der Geschäftsführung",
		"Schulung",
		"Erste UE erfasst",
		"Go-live: Projekt schließen, offene Punkte als Tickets",
	],
}

PREISRECHNER_SKRIPT = """// Preisrechner im Deal (BO-05). Rechnet sofort im Formular; maßgeblich ist die Rechnung beim Speichern.
const tc_rechnen = (frm) => {
	if (!frm.doc.tc_paket) return;
	frappe.call("tc_backoffice.vertrieb.preisrechner", {
		paket: frm.doc.tc_paket, laufzeit: frm.doc.tc_laufzeit || "Monat",
		teilnehmer: frm.doc.tc_teilnehmer || 0, ue_je_teilnehmer: frm.doc.tc_ue_je_teilnehmer || 0,
	}).then((r) => { for (const [k, v] of Object.entries(r.message || {})) frm.set_value(k, v); });
};
frappe.ui.form.on("CRM Deal", {
	tc_paket: tc_rechnen, tc_laufzeit: tc_rechnen, tc_teilnehmer: tc_rechnen, tc_ue_je_teilnehmer: tc_rechnen,
});
"""


def einrichten():
	_felder()
	_waehrung()
	_stufen()
	_listen()
	_masken()
	_ansichten()
	_uebersetzungen()
	_webformular()
	_skript()
	_projektvorlagen()
	_helpdesk()
	bundesland.nachziehen()


def _felder():
	lead, vorher = [], "organization"
	for f in QUALI:
		lead.append({**f, "insert_after": vorher})
		vorher = f["fieldname"]
	deal, vorher = [], "next_step"
	for f in DEAL:
		deal.append({**f, "insert_after": vorher})
		vorher = f["fieldname"]
	felder = {"CRM Lead": lead, "CRM Deal": deal}
	if frappe.db.exists("DocType", "HD Ticket"):
		felder["HD Ticket"] = TICKET
	# „Einwilligung E-Mail“ war ein Haken. Frappe ändert den Typ eines Feldes nicht, deshalb wird das alte Feld
	# entfernt und neu angelegt; die Spalte mit den Werten bleibt dabei stehen.
	for doctype in ("CRM Lead", "CRM Deal"):
		for name in frappe.get_all("Custom Field", filters={"dt": doctype, "fieldname": "tc_einwilligung_email", "fieldtype": "Check"}, pluck="name"):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True)
	create_custom_fields(felder, update=True)
	# Der gesetzte Haken wird „Ja“, der leere bleibt offen (nie „Nein“).
	for doctype in ("CRM Lead", "CRM Deal"):
		frappe.db.set_value(doctype, {"tc_einwilligung_email": "1"}, "tc_einwilligung_email", "Ja", update_modified=False)
		frappe.db.set_value(doctype, {"tc_einwilligung_email": "0"}, "tc_einwilligung_email", "", update_modified=False)


def _anlegen(doctype: str, name: str, werte: dict):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **werte}).insert(ignore_permissions=True)


def _waehrung():
	"""Frappe CRM rechnet sonst in INR und fragt Wechselkurse im Netz ab."""
	if not frappe.db.exists("DocType", "FCRM Settings"):
		return
	if frappe.db.get_single_value("FCRM Settings", "currency") != "EUR":
		frappe.db.set_single_value("FCRM Settings", "currency", "EUR")
	# Der englische Einrichtungsassistent des CRM (Postfach verbinden, Beispieldaten) entfällt: eingerichtet wird hier
	if frappe.get_meta("FCRM Settings").has_field("setup_completed") and not frappe.db.get_single_value("FCRM Settings", "setup_completed"):
		frappe.db.set_single_value("FCRM Settings", "setup_completed", 1)


def _stufen():
	_stufen_setzen("CRM Lead Status", "lead_status", "CRM Lead", LEAD_STUFEN, LEAD_UMZUG)
	_stufen_setzen("CRM Deal Status", "deal_status", "CRM Deal", DEAL_STUFEN, DEAL_UMZUG)


def _stufen_setzen(doctype: str, feld: str, beleg: str, stufen: list, umzug: dict):
	"""Legt genau die eigenen Stufen an, zieht Belege aus fremden Stufen um und entfernt diese."""
	namen = [s[0] for s in stufen]
	for i, (name, art, farbe, *rest) in enumerate(stufen):
		werte = {feld: name, "type": art, "color": farbe, "position": i + 1}
		if rest:
			werte["probability"] = rest[0]
		if frappe.db.exists(doctype, name):
			frappe.db.set_value(doctype, name, {k: v for k, v in werte.items() if k != feld})
		else:
			frappe.get_doc({"doctype": doctype, **werte}).insert(ignore_permissions=True)
	for fremd in frappe.get_all(doctype, filters={"name": ["not in", namen]}, pluck="name"):
		ziel = umzug.get(fremd, namen[0])
		for name in frappe.get_all(beleg, filters={"status": fremd}, pluck="name"):
			frappe.db.set_value(beleg, name, "status", ziel, update_modified=False)
			frappe.get_doc(beleg, name).add_comment(
				"Info", f"Stufe „{fremd}“ gibt es nicht mehr, der Eintrag steht jetzt in „{ziel}“."
			)
		frappe.delete_doc(doctype, fremd, force=True, ignore_permissions=True)


def _nur_eigene(doctype: str, namen: list):
	"""Entfernt mitgelieferte Listeneinträge einer App, die nirgends verwendet sind (Auswahl nur auf Deutsch)."""
	for fremd in frappe.get_all(doctype, filters={"name": ["not in", namen]}, pluck="name"):
		frappe.db.savepoint("tc_loeschen")
		try:
			frappe.delete_doc(doctype, fremd, ignore_permissions=True)
		except frappe.LinkExistsError:
			frappe.db.rollback(save_point="tc_loeschen")
			frappe.clear_messages()


def kanban_spalten(doctype: str, vorhandene=None) -> list:
	"""Spalten der Pipeline: die eigenen Stufen in ihrer Reihenfolge und mit ihrer Farbe. Was die Ansicht je Spalte
	sonst gespeichert hat (Reihenfolge der Karten), bleibt."""
	alt = {s.get("name"): s for s in vorhandene or [] if isinstance(s, dict)}
	return [{**alt.get(name, {}), "name": name, "color": farbe} for name, _art, farbe, *_rest in STUFEN[doctype]]


def _ansichten():
	"""Pipeline (Kanban) von Leads und Deals mit den Farben der Stufen.

	Ohne gespeicherte Ansicht färbt die CRM-Oberfläche die Spalten der Reihe nach aus ihrer Palette (die vierte
	Spalte rot, also „Gewonnen“ rot). Deshalb gibt es je Belegart eine Standardansicht für alle (ohne Benutzer);
	Ansichten einzelner Personen bekommen dieselben Spalten beim Speichern (vertrieb.ansicht_vor_speichern)."""
	from tc_backoffice.vertrieb import ansicht_vor_speichern

	for doctype, (titel, felder) in KANBAN.items():
		standard = frappe.get_all("CRM View Settings", filters={"dt": doctype, "type": "kanban", "is_standard": 1}, fields=["name", "user"])
		if not any(not v.user for v in standard):
			ansicht = frappe.get_doc(
				{
					"doctype": "CRM View Settings",
					"label": "Kanban",
					"type": "kanban",
					"dt": doctype,
					"route_name": doctype.removeprefix("CRM ") + "s",
					"is_standard": 1,
					"column_field": "status",
					"title_field": titel,
					"kanban_fields": json.dumps(felder),
					"kanban_columns": json.dumps(kanban_spalten(doctype)),
					"filters": "{}",
					"order_by": "modified desc",
					"columns": "[]",
					"rows": "[]",
				}
			).insert(ignore_permissions=True)
			# Für alle heißt im CRM: Benutzer ist die leere Zeichenkette (Frappe speichert ein leeres Link-Feld sonst als NULL)
			ansicht.db_set("user", "", update_modified=False)
		# Vorhandene Ansichten (auch eigene der Personen) auf die Stufen und ihre Farben bringen
		for name in frappe.get_all("CRM View Settings", filters={"dt": doctype, "type": "kanban"}, pluck="name"):
			doc = frappe.get_doc("CRM View Settings", name)
			vorher = doc.kanban_columns
			ansicht_vor_speichern(doc)
			if doc.kanban_columns != vorher:
				doc.db_set("kanban_columns", doc.kanban_columns, update_modified=False)


def _uebersetzungen():
	from tc_backoffice.einrichtung.plattform import titel_uebersetzen

	titel_uebersetzen(UEBERSETZUNGEN)


def _masken():
	"""Ergänzt die Layouts der CRM-Oberfläche um die eigenen Abschnitte. Vorhandene Abschnitte bleiben, wie sie sind."""
	for (doctype, art), abschnitte in MASKEN.items():
		name = frappe.db.exists("CRM Fields Layout", {"dt": doctype, "type": art})
		doc = frappe.get_doc("CRM Fields Layout", name) if name else frappe.new_doc("CRM Fields Layout")
		layout = json.loads(doc.layout) if doc.get("layout") else []
		# Quick Entry kennt beide Formen: Liste von Abschnitten oder Reiter mit Abschnitten
		ziel = layout[0]["sections"] if layout and "sections" in layout[0] else layout
		fehlend = [a for a in abschnitte if not any(s.get("name") == a[0] for s in ziel)]
		if not fehlend:
			continue
		for kennung, titel, felder in fehlend:
			ziel.append({"name": kennung, "label": titel, "opened": True, "columns": [{"name": f"{kennung}_spalte", "fields": felder}]})
		doc.update({"dt": doctype, "type": art, "layout": json.dumps(layout)})
		doc.save(ignore_permissions=True)


def _listen():
	for q in QUELLEN:
		_anlegen("CRM Lead Source", q, {"source_name": q})
	for g in VERLUSTGRUENDE:
		_anlegen("CRM Lost Reason", g, {"lost_reason": g})
	_nur_eigene("CRM Lead Source", QUELLEN)
	_nur_eigene("CRM Lost Reason", VERLUSTGRUENDE)


WEBFORMULAR = [
	{"fieldname": "organization", "fieldtype": "Data", "label": "Träger", "reqd": 1},
	{"fieldname": "first_name", "fieldtype": "Data", "label": "Vorname", "reqd": 1},
	{"fieldname": "last_name", "fieldtype": "Data", "label": "Nachname"},
	# Funktion und Standorte sind Pflicht der Stufe „Neu“: Ohne sie nähme das CRM die Anfrage nicht an
	{"fieldname": "tc_ansprechpartner_funktion", "fieldtype": "Data", "label": "Funktion", "reqd": 1},
	{"fieldname": "email", "fieldtype": "Data", "label": "E-Mail", "options": "Email", "reqd": 1},
	{"fieldname": "mobile_no", "fieldtype": "Data", "label": "Telefon"},
	{"fieldname": "tc_standorte", "fieldtype": "Int", "label": "Zahl der Standorte", "reqd": 1},
	# Haken im Formular; am Lead steht danach „Ja“ (vertrieb.lead_vor_anlage)
	{"fieldname": "tc_einwilligung_email", "fieldtype": "Check", "label": "Ich bin mit Rückmeldung per E-Mail einverstanden", "reqd": 1},
]


def _webformular():
	"""Webformular „Anfrage“ der Website: legt einen Lead an (Gäste, ohne Anmeldung)."""
	name = frappe.db.exists("Web Form", {"route": "anfrage"})
	if name:
		# Pflichtangaben nachziehen; Texte und Reihenfolge darf die Website-Pflege ändern
		pflicht = {f["fieldname"] for f in WEBFORMULAR if f.get("reqd")}
		doc = frappe.get_doc("Web Form", name)
		offen = [f for f in doc.web_form_fields if f.fieldname in pflicht and not f.reqd]
		for f in offen:
			f.reqd = 1
		if offen:
			doc.save(ignore_permissions=True)
		return
	frappe.get_doc(
		{
			"doctype": "Web Form",
			"name": "anfrage",
			"title": "Anfrage an Träger Complete",
			"route": "anfrage",
			"doc_type": "CRM Lead",
			"module": "Traeger Complete",
			"is_standard": 0,
			"published": 1,
			"login_required": 0,
			"allow_edit": 0,
			"allow_multiple": 1,
			"success_message": "Danke, wir melden uns.",
			"web_form_fields": WEBFORMULAR,
		}
	).insert(ignore_permissions=True, set_name="anfrage")


def _skript():
	name = "TC Preisrechner Deal"
	doc = frappe.get_doc("Client Script", name) if frappe.db.exists("Client Script", name) else frappe.new_doc("Client Script")
	if doc.get("script") == PREISRECHNER_SKRIPT and doc.enabled:
		return
	doc.update({"name": name, "dt": "CRM Deal", "view": "Form", "enabled": 1, "script": PREISRECHNER_SKRIPT, "module": "Traeger Complete"})
	if doc.is_new():
		doc.insert(ignore_permissions=True, set_name=name)
	else:
		doc.save(ignore_permissions=True)


def _projektvorlagen():
	for vorlage, aufgaben in PROJEKTVORLAGEN.items():
		if frappe.db.exists("Project Template", vorlage):
			continue
		zeilen = []
		for titel in aufgaben:
			subject = f"{vorlage}: {titel}"
			name = frappe.db.get_value("Task", {"subject": subject, "is_template": 1})
			if not name:
				name = frappe.get_doc({"doctype": "Task", "subject": subject, "is_template": 1}).insert(ignore_permissions=True).name
			zeilen.append({"task": name, "subject": subject})
		frappe.get_doc({"doctype": "Project Template", "name": vorlage, "tasks": zeilen}).insert(ignore_permissions=True, set_name=vorlage)


def _helpdesk():
	if not frappe.db.exists("DocType", "HD Ticket Type"):
		return
	for name, beschreibung in TICKETARTEN:
		if not frappe.db.exists("HD Ticket Type", name):
			doc = frappe.get_doc({"doctype": "HD Ticket Type", "description": beschreibung})
			doc.insert(ignore_permissions=True, set_name=name)
	# Die mitgelieferten englischen Arten verschwinden, soweit kein Ticket sie trägt.
	# „Unspecified“ bleibt: Helpdesk setzt es selbst als Rückfall ein.
	_nur_eigene("HD Ticket Type", [t[0] for t in TICKETARTEN] + ["Unspecified"])
	if frappe.get_meta("HD Settings").has_field("auto_set_customer_from_contact"):
		frappe.db.set_single_value("HD Settings", "auto_set_customer_from_contact", 1)
	from tc_backoffice.support import alle_kunden_abgleichen

	alle_kunden_abgleichen()
