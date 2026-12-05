"""BO-19: Felder, Checklisten-Vorlagen und Navigation für Ein- und Austritt (Plan, Team: Ein- und Austritt).

Legt nur Fehlendes an; was Menschen im Desk an Vorlagen oder Stufen geändert haben, bleibt.
Die Vorlagen sind ein Vorschlag (Bestätigung offen) und im Desk unter „Checklisten-Vorlagen“ änderbar.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ZUORDNUNG = "TC Rollenprofil Zuordnung"

FELDER = {
	"Designation": [
		{
			"fieldname": "tc_rollenprofile",
			"label": "Rollenprofile (Frappe-Konto)",
			"fieldtype": "Table MultiSelect",
			"options": ZUORDNUNG,
			"insert_after": "designation_name",
			"description": "Diese Rollenprofile erhält das Frappe-Konto beim Eintritt (Träger Complete).",
		}
	],
	"Employee": [
		{
			"fieldname": "tc_rollenprofile",
			"label": "Rollenprofile (Frappe-Konto)",
			"fieldtype": "Table MultiSelect",
			"options": ZUORDNUNG,
			"insert_after": "designation",
			"description": "Leer = Rollenprofile der Stelle. Profile mit System Manager vergibt die Technik von Hand.",
		},
		{"fieldname": "tc_ein_austritt_tab", "label": "Ein- und Austritt", "fieldtype": "Tab Break", "insert_after": "old_parent"},
		{
			"fieldname": "tc_erhalten_html",
			"label": "Erhaltene Zugänge und Gegenstände",
			"fieldtype": "HTML",
			"insert_after": "tc_ein_austritt_tab",
		},
	],
	"Role Profile": [
		{
			"fieldname": "tc_betreiber_stufe",
			"label": "Stufe in der Betreiber-Plattform",
			"fieldtype": "Select",
			"options": "\nSupport\nVerwaltung\nLöschen",
			"insert_after": "role_profile",
			"description": "Steht in der Checkliste beim Eintritt. Leer = kein Betreiberkonto.",
		}
	],
}

# Plan, Rechte in der Betreiber-Plattform. „Löschen“ vergibt die Technik bewusst von Hand.
STUFEN = {"TC Onboarding und Support": "Support", "TC Technik und Betrieb": "Verwaltung"}

IT = "TC Technik"
GF = "TC Geschäftsführung"
HR = "TC HR"

VERTRAG, DATENSCHUTZ, GERAETE, KONTEN, UEBERGABE = (
	"Vertrag und Personal",
	"Datenschutz und Belehrungen",
	"Geräte und Schlüssel",
	"Konten und Zugänge",
	"Übergabe",
)

# Beispiel-Vorlagen (Vorschlag, im Desk änderbar): Name -> (Rollenprofil oder None = für alle, Beschreibung, Punkte).
# Punkt: (Bereich, beim Eintritt, beim Austritt, verantwortlich, Frist beim Austritt in Tagen)
VORLAGEN = {
	"Alle Mitarbeitenden": (
		None,
		"Gilt für jede Person, zusätzlich zu den Vorlagen ihrer Rollen.",
		[
			(VERTRAG, "Arbeitsvertrag beidseitig unterschrieben ablegen.", "Kündigung oder Aufhebungsvertrag ablegen, Eingang bestätigen.", HR, 0),
			(VERTRAG, "Personalfragebogen mit Steuer-ID, Sozialversicherungsnummer, Krankenkasse und Bankverbindung einholen.", None, HR, 0),
			(VERTRAG, "Anmeldung zur Lohnabrechnung an den Steuerberater senden.", "Abmeldung zum Austrittsdatum an den Steuerberater senden.", HR, 0),
			(VERTRAG, "Personalakte anlegen.", "Personalakte schließen, Aufbewahrungsfristen vermerken.", HR, 0),
			(VERTRAG, None, "Resturlaub und Überstunden abrechnen.", HR, 0),
			(VERTRAG, None, "Arbeitszeugnis ausstellen.", GF, 14),
			(VERTRAG, None, "Arbeitsbescheinigung für die Agentur für Arbeit ausstellen, falls gewünscht.", HR, 14),
			(DATENSCHUTZ, "Verpflichtung auf Vertraulichkeit und Datenschutz (DSGVO) unterschreiben lassen.", "Auf die fortgeltende Verschwiegenheit hinweisen.", HR, 0),
			(DATENSCHUTZ, "Belehrung zum Sozialgeheimnis (Sozialdaten der Träger) unterschreiben lassen.", None, HR, 0),
			(DATENSCHUTZ, "Datenschutz-Schulung durchführen und vermerken.", None, HR, 0),
			(DATENSCHUTZ, "Unterweisung Arbeitsschutz und Bildschirmarbeit durchführen.", None, HR, 0),
			(GERAETE, "Laptop ausgeben, Festplatte verschlüsselt, Übergabe quittieren lassen.", "Laptop zurücknehmen, Daten sichern, Gerät zurücksetzen.", IT, 0),
			(GERAETE, "Büroschlüssel oder Zugangskarte ausgeben, Nummer notieren.", "Büroschlüssel oder Zugangskarte zurücknehmen.", GF, 0),
			(KONTEN, "Konto und Postfach in Microsoft 365 anlegen.", "Konto in Microsoft 365 sperren, Postfach übergeben oder weiterleiten.", IT, 0),
			(KONTEN, "Nebenstelle in sipgate einrichten.", "Nebenstelle in sipgate sperren.", IT, 0),
			(KONTEN, "In 1Password einladen, Tresore nach Rolle freigeben.", "Zugang zu 1Password entziehen.", IT, 0),
			(KONTEN, "Zwei-Faktor-Anmeldung für Frappe einrichten.", None, IT, 0),
			(KONTEN, None, "Geteilte Passwörter binnen 24 Stunden wechseln.", IT, 1),
			(UEBERGABE, "Einarbeitungsplan und Ansprechperson festlegen.", None, GF, 0),
			(UEBERGABE, None, "Offene Deals und Tickets neu zuweisen.", GF, 0),
			(UEBERGABE, None, "Laufende Aufgaben und Kalendertermine übergeben.", GF, 0),
		],
	),
	"Technik und Betrieb": (
		"TC Technik und Betrieb",
		None,
		[
			(KONTEN, "Eigenes Admin-Konto in Frappe (System Manager) von Hand anlegen, getrennt vom Alltagskonto.", "Admin-Konto in Frappe deaktivieren.", IT, 0),
			(KONTEN, "Betreiberkonto per Skript auf dem Server anlegen, Stufe aus dem Kopf dieser Checkliste.", "Betreiberkonto im Produkt per Skript sperren.", IT, 0),
			(KONTEN, "Zur Organisation in GitHub einladen.", "Aus der Organisation in GitHub entfernen.", IT, 0),
			(KONTEN, "Zugang zum Hetzner-Projekt einrichten.", "Zugang zum Hetzner-Projekt entziehen.", IT, 0),
			(KONTEN, "SSH-Schlüssel auf den Servern hinterlegen.", "SSH-Schlüssel von allen Servern entfernen.", IT, 0),
			(GERAETE, "Sicherheitsschlüssel (FIDO2) ausgeben.", "Sicherheitsschlüssel zurücknehmen und aus allen Konten austragen.", IT, 0),
		],
	),
	"Onboarding und Support": (
		"TC Onboarding und Support",
		None,
		[
			(KONTEN, "Betreiberkonto per Skript auf dem Server anlegen, Stufe aus dem Kopf dieser Checkliste.", "Betreiberkonto im Produkt per Skript sperren.", IT, 0),
			(KONTEN, "Im Helpdesk als Bearbeiter eintragen, Team zuordnen.", "Im Helpdesk austragen, offene Tickets neu zuweisen.", IT, 0),
		],
	),
	"Vertrieb (AE)": (
		"TC Vertrieb (AE)",
		None,
		[
			(KONTEN, "E-Mail-Signatur und Terminbuchung im Kalender einrichten.", "Terminbuchung abschalten, Kalenderlink entfernen.", IT, 0),
			(UEBERGABE, "Gebiet und Kundenliste zuweisen.", "Kunden und offene Angebote neu zuweisen.", GF, 0),
		],
	),
	"SDR": (
		"TC SDR",
		None,
		[
			(UEBERGABE, "Lead-Listen und Gesprächsleitfaden übergeben.", "Offene Leads neu zuweisen.", GF, 0),
		],
	),
	"Buchhaltung": (
		"TC Buchhaltung",
		None,
		[
			(KONTEN, "Zugang zu Revolut Business mit passender Rolle einrichten.", "Zugang zu Revolut Business entziehen.", GF, 0),
			(GERAETE, "Revolut-Karte bestellen und Limit setzen.", "Revolut-Karte sperren.", GF, 0),
			(KONTEN, "Zugang zum Portal des Steuerberaters einrichten.", "Zugang zum Portal des Steuerberaters entziehen.", GF, 0),
		],
	),
	"Geschäftsführung": (
		"TC Geschäftsführung",
		None,
		[
			(KONTEN, "Zugang zu Revolut Business mit Freigaberecht einrichten.", "Zugang und Freigaberecht in Revolut Business entziehen.", GF, 0),
			(GERAETE, "Revolut-Karte bestellen und Limit setzen.", "Revolut-Karte sperren.", GF, 0),
		],
	),
	"HR": (
		"TC HR",
		None,
		[
			(KONTEN, "Zugang zu den Lohnunterlagen beim Steuerberater einrichten.", "Zugang zu den Lohnunterlagen entziehen.", GF, 0),
		],
	),
}


def einrichten():
	create_custom_fields(FELDER, update=True)
	for profil, stufe in STUFEN.items():
		if frappe.db.exists("Role Profile", profil) and not frappe.db.get_value("Role Profile", profil, "tc_betreiber_stufe"):
			# set_value statt save: Speichern eines Profils speichert sonst jedes Konto mit diesem Profil neu.
			frappe.db.set_value("Role Profile", profil, "tc_betreiber_stufe", stufe)
	for name, (profil, beschreibung, punkte) in VORLAGEN.items():
		if frappe.db.exists("TC Checklistenvorlage", name):
			continue
		if profil and (not frappe.db.exists("Role Profile", profil) or frappe.db.exists("TC Checklistenvorlage", {"rollenprofil": profil})):
			continue
		frappe.get_doc(
			{
				"doctype": "TC Checklistenvorlage",
				"vorlage": name,
				"fuer_alle": int(profil is None),
				"rollenprofil": profil,
				"aktiv": 1,
				"beschreibung": beschreibung or f"Zusätzliche Punkte für die Rolle {profil.removeprefix('TC ')}.",
				"punkte": [
					{"bereich": b, "aufgabe_eintritt": e, "aufgabe_austritt": a, "verantwortlich": v, "frist_austritt_tage": f}
					for b, e, a, v, f in punkte
				],
			}
		).insert(ignore_permissions=True)
	personalwesen()
	if frappe.conf.get("developer_mode"):
		beispiel()


SEITENLEISTE = "Ein- und Austritt"


def personalwesen():
	"""Eintrag „Ein- und Austritt“ in der Leiste von Personalwesen (Dock der App hrms, Ebene der Site).

	Wie navigation.py nur über die Anordnung für alle; die Dateien von HRMS bleiben unberührt.
	Was ein Workspace Manager im Desk umsortiert oder ausgeblendet hat, bleibt stehen.
	"""
	if "hrms" not in frappe.get_installed_apps() or not frappe.db.exists("DocType", "Dock"):
		return
	if not frappe.db.exists("Sidebar", SEITENLEISTE):
		return
	from frappe.desk.doctype.dock.dock import dock_key, get_site_dock, resolve_app_dock, save_site_dock

	vorher = get_site_dock("hrms")
	zeilen = [dict(z) for z in vorher]
	genannt = {dock_key(z) for z in zeilen}
	for eintrag in resolve_app_dock("hrms", upto="app", gated=False) or []:
		if dock_key(eintrag) not in genannt:
			zeilen.append({"link_type": eintrag["link_type"], "link_to": eintrag["link_to"], "url": eintrag.get("url"), "hidden": 0})
	if any(z.get("link_type") == "Sidebar" and z.get("link_to") == SEITENLEISTE for z in zeilen):
		if len(zeilen) == len(vorher):
			return
	else:
		zeilen.append({"link_type": "Sidebar", "link_to": SEITENLEISTE, "icon": "clipboard-check", "title": SEITENLEISTE, "added": 1, "hidden": 0})
	save_site_dock("hrms", zeilen)


BEISPIEL_MAIL = "beispiel.neu@beispiel.invalid"


def beispiel():
	"""Nur in Entwicklungsumgebungen: erfundene Person (SDR und Vertrieb) mit Eintritts-Checkliste, damit der
	Ablauf sichtbar ist. Start in vier Wochen, daher noch ohne Frappe-Konto; zwei Punkte schon erledigt."""
	from frappe.utils import add_days, today

	from tc_backoffice import team
	from tc_backoffice.einrichtung.grunddaten import firma

	if frappe.db.exists("Employee", {"company_email": BEISPIEL_MAIL}) or not frappe.db.exists("Company", firma()):
		return
	geschlecht = frappe.get_all("Gender", pluck="name", limit=1)
	ma = frappe.get_doc(
		{
			"doctype": "Employee",
			"first_name": "Beispiel",
			"last_name": "Neu",
			"gender": geschlecht[0] if geschlecht else None,
			"date_of_birth": "1995-05-05",
			"date_of_joining": add_days(today(), 28),
			"company": firma(),
			"status": "Active",
			"company_email": BEISPIEL_MAIL,
			"tc_rollenprofile": [{"rollenprofil": p} for p in ("TC SDR", "TC Vertrieb (AE)") if frappe.db.exists("Role Profile", p)],
		}
	).insert(ignore_permissions=True)
	liste = team.checkliste(ma.name, "Eintritt")
	if liste:
		for punkt in liste.punkte:
			if punkt.aufgabe.startswith(("Arbeitsvertrag", "Laptop ausgeben")):
				punkt.erledigt = 1
		liste.save(ignore_permissions=True)
