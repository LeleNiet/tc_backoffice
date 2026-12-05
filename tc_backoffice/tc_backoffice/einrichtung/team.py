"""BO-19: Felder und Zugänge für Ein- und Austritt (Plan, Team: Ein- und Austritt).

Legt nur Fehlendes an; was Menschen im Desk an Zugängen oder Stufen geändert haben, bleibt.
Die Zugänge sind ein Vorschlag nach dem Plan; welcher Zugang für welches Rollenprofil gilt,
ist im Desk unter „TC Zugang“ änderbar.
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
		}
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

TECHNIK = "TC Technik und Betrieb"
IT = "TC Technik"
GF = "TC Geschäftsführung"

# (Zugang, verantwortlich, nur für Profile, Eintritt, Austritt, Frist Austritt in Tagen)
ZUGAENGE = [
	("Microsoft 365", IT, [], "Konto und Postfach in Microsoft 365 anlegen.", "Konto in Microsoft 365 sperren, Postfach übergeben.", 0),
	("sipgate", IT, [], "Nebenstelle in sipgate einrichten.", "Nebenstelle in sipgate sperren.", 0),
	(
		"Betreiberkonto im Produkt",
		IT,
		["TC Onboarding und Support", TECHNIK],
		"Betreiberkonto per Skript auf dem Server anlegen, mit der Stufe aus dem Kopf dieser Checkliste.",
		"Betreiberkonto im Produkt per Skript sperren.",
		0,
	),
	("1Password", IT, [], "In 1Password einladen, Tresore nach Rolle freigeben.", "Zugang zu 1Password entziehen.", 0),
	("Revolut-Karte", GF, [GF, "TC Buchhaltung"], "Revolut-Karte bestellen und Limit setzen.", "Revolut-Karte sperren.", 0),
	("GitHub", IT, [TECHNIK], "Zur Organisation in GitHub einladen.", "Aus der Organisation in GitHub entfernen.", 0),
	("Hetzner", IT, [TECHNIK], "Zugang zum Hetzner-Projekt einrichten.", "Zugang zum Hetzner-Projekt entziehen.", 0),
	("Geteilte Passwörter", IT, [], None, "Geteilte Passwörter binnen 24 Stunden wechseln.", 1),
	("Deals und Tickets", GF, [], None, "Offene Deals und Tickets neu zuweisen.", 0),
]


def einrichten():
	create_custom_fields(FELDER, update=True)
	for profil, stufe in STUFEN.items():
		if frappe.db.exists("Role Profile", profil) and not frappe.db.get_value("Role Profile", profil, "tc_betreiber_stufe"):
			# set_value statt save: Speichern eines Profils speichert sonst jedes Konto mit diesem Profil neu.
			frappe.db.set_value("Role Profile", profil, "tc_betreiber_stufe", stufe)
	for reihenfolge, (name, verantwortlich, profile, eintritt, austritt, frist) in enumerate(ZUGAENGE, start=1):
		if frappe.db.exists("TC Zugang", name):
			continue
		frappe.get_doc(
			{
				"doctype": "TC Zugang",
				"zugang": name,
				"verantwortlich": verantwortlich,
				"reihenfolge": reihenfolge * 10,
				"aktiv": 1,
				"bei_eintritt": int(bool(eintritt)),
				"bei_austritt": int(bool(austritt)),
				"aufgabe_eintritt": eintritt,
				"aufgabe_austritt": austritt,
				"frist_tage": frist,
				"rollenprofile": [{"rollenprofil": p} for p in profile if frappe.db.exists("Role Profile", p)],
			}
		).insert(ignore_permissions=True)
