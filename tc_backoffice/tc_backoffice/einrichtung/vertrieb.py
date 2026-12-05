"""BO-05: Einrichtung von Vertrieb (Frappe CRM), Onboarding (Projektvorlagen) und Support (Helpdesk).

Die Regeln selbst (Pflichtfelder je Stufe, Preisrechner, Dubletten, Zuweisung) stehen in
tc_backoffice/vertrieb.py und tc_backoffice/support.py.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

# Stufen des Plans (1. Vertrieb). Lead-Stufen im Lead, ab „Termin“ ein Deal.
LEAD_STUFEN = [("Neu", "Open", "gray"), ("Nicht erreicht", "On Hold", "pink"), ("Qualifiziert", "Ongoing", "blue")]
DEAL_STUFEN = [
	("Termin", "Open", "gray", 20),
	("Demo", "Ongoing", "blue", 40),
	("Angebot", "Ongoing", "pink", 60),
	("Vertrag", "Ongoing", "green", 80),
	("Gewonnen", "Won", "green", 100),
	("Verloren", "Lost", "red", 0),
]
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
QUALI = [
	dict(fieldname="tc_ansprechpartner_funktion", label="Funktion des Ansprechpartners", fieldtype="Data"),
	dict(fieldname="tc_standorte", label="Zahl der Standorte", fieldtype="Int"),
	dict(fieldname="tc_einwilligung_email", label="Einwilligung E-Mail", fieldtype="Check"),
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
]
TICKET = [
	dict(fieldname="tc_mandant", label="Mandant (Kurzname)", fieldtype="Data", insert_after="ticket_type"),
	dict(fieldname="tc_schritte", label="Schritte", fieldtype="Small Text", insert_after="tc_mandant"),
	dict(fieldname="tc_erwartet", label="Erwartetes Ergebnis", fieldtype="Small Text", insert_after="tc_schritte"),
]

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
	_webformular()
	_skript()
	_projektvorlagen()
	_helpdesk()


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
	create_custom_fields(felder, update=True)


def _anlegen(doctype: str, name: str, werte: dict):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **werte}).insert(ignore_permissions=True)


def _waehrung():
	"""Frappe CRM rechnet sonst in INR und fragt Wechselkurse im Netz ab."""
	if frappe.db.exists("DocType", "FCRM Settings") and frappe.db.get_single_value("FCRM Settings", "currency") != "EUR":
		frappe.db.set_single_value("FCRM Settings", "currency", "EUR")


def _stufen():
	for i, (name, art, farbe) in enumerate(LEAD_STUFEN):
		_anlegen("CRM Lead Status", name, {"lead_status": name, "type": art, "color": farbe, "position": 100 + i})
	for i, (name, art, farbe, wahrsch) in enumerate(DEAL_STUFEN):
		_anlegen("CRM Deal Status", name, {"deal_status": name, "type": art, "color": farbe, "position": 100 + i, "probability": wahrsch})


def _listen():
	for q in QUELLEN:
		_anlegen("CRM Lead Source", q, {"source_name": q})
	for g in VERLUSTGRUENDE:
		_anlegen("CRM Lost Reason", g, {"lost_reason": g})


def _webformular():
	"""Webformular „Anfrage“ der Website: legt einen Lead an (Gäste, ohne Anmeldung)."""
	if frappe.db.exists("Web Form", {"route": "anfrage"}):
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
			"web_form_fields": [
				{"fieldname": "organization", "fieldtype": "Data", "label": "Träger", "reqd": 1},
				{"fieldname": "first_name", "fieldtype": "Data", "label": "Vorname", "reqd": 1},
				{"fieldname": "last_name", "fieldtype": "Data", "label": "Nachname"},
				{"fieldname": "tc_ansprechpartner_funktion", "fieldtype": "Data", "label": "Funktion"},
				{"fieldname": "email", "fieldtype": "Data", "label": "E-Mail", "options": "Email", "reqd": 1},
				{"fieldname": "mobile_no", "fieldtype": "Data", "label": "Telefon"},
				{"fieldname": "tc_standorte", "fieldtype": "Int", "label": "Zahl der Standorte"},
				{"fieldname": "tc_einwilligung_email", "fieldtype": "Check", "label": "Ich bin mit Rückmeldung per E-Mail einverstanden", "reqd": 1},
			],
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
	if frappe.get_meta("HD Settings").has_field("auto_set_customer_from_contact"):
		frappe.db.set_single_value("HD Settings", "auto_set_customer_from_contact", 1)
	from tc_backoffice.support import alle_kunden_abgleichen

	alle_kunden_abgleichen()
