"""Bereiche, die Träger Complete nicht nutzt, aus der Leiste links im Desk ausblenden.

Grundlage ist der Plan (Abschnitt „Apps und Module“, Spalte „Bewusst ausgeblendet“). Frappe v16
zeigt links je App deren „Dock“; ausgeblendet wird über die Anordnung für alle (die Ebene der
Site, wie „Leiste verwalten“ im Desk sie für alle speichert). Die Dateien der Apps bleiben
unberührt, nichts wird gelöscht. Wer die Rechte hat, erreicht einen Bereich weiter über die Suche
oder einen Link; ausgeblendet ist kein Schutz, die Rechte regeln die Rollen.

Läuft in `einrichten()` und nach jedem `bench migrate` (Hook `after_migrate`), damit die Auswahl
auch nach einer Aktualisierung gilt. Was ein Workspace Manager im Desk zusätzlich ausgeblendet
oder umsortiert hat, bleibt stehen; neue Einträge einer App kommen sichtbar ans Ende.
"""

import frappe

# App -> Einträge der Leiste (Name des Sidebars), die für alle ausgeblendet sind.
AUSGEBLENDET = {
	"erpnext": [
		"Buying",  # Einkauf mit Bestellungen; Eingangsrechnungen stehen unter Buchhaltung, Lieferanten über die Suche
		"Stock",  # Lager; Artikel für Angebote und Rechnungen stehen unter Verkauf
		"Manufacturing",  # Fertigung
		"Quality",  # Qualität
		"Portal",  # Kundenportal von ERPNext; Kunden arbeiten im Produkt
		"CRM",  # altes CRM-Modul, ersetzt durch Frappe CRM (von ERPNext schon ausgeblendet)
		"Support",  # altes Support-Modul, ersetzt durch Helpdesk (von ERPNext schon ausgeblendet)
	],
	"hrms": [
		"Shift & Attendance",  # Schichten; Arbeitszeit über Working Time
		"Payroll",  # Lohn rechnet der Steuerberater
		"Performance",  # Mitarbeitergespräche
		"Recruitment",  # Bewerbermanagement
		"Tax & Benefits",  # Lohnsteuer und Zuschläge (gehört zum Lohn)
	],
}


# Eigene Leisten, die in der Leiste einer fremden App erscheinen (Wunsch Nutzer 5.12.2026: App Control nur für die
# Steuerung des Produkts, alles andere dort, wo es fachlich hingehört). Die Leisten liegen im Modul „Abrechnung und
# Bank“ ohne Workspace, damit sie nicht die Startseite von App Control übernehmen. „Ein- und Austritt“ hängt
# einrichtung/team.personalwesen ins Personalwesen.
EINGEHAENGT = {
	"erpnext": [("Verträge und Abrechnung", "receipt-text"), ("Bank und Belege", "landmark")],
}


def einrichten():
	if not frappe.db.exists("DocType", "Dock"):
		return
	for app, eintraege in AUSGEBLENDET.items():
		if app in frappe.get_installed_apps():
			_app(app, set(eintraege))
	for app, leisten in EINGEHAENGT.items():
		if app in frappe.get_installed_apps():
			einhaengen(app, leisten)


def einhaengen(app: str, leisten: list[tuple[str, str]]):
	"""Eigene Leisten sichtbar ans Ende der Leiste von `app` (Ebene der Site); Umsortiertes bleibt stehen."""
	from frappe.desk.doctype.dock.dock import dock_key, get_site_dock, resolve_app_dock, save_site_dock

	vorher = get_site_dock(app)
	zeilen = [dict(z) for z in vorher]
	genannt = {dock_key(z) for z in zeilen}
	for eintrag in resolve_app_dock(app, upto="app", gated=False) or []:
		if dock_key(eintrag) not in genannt:
			zeilen.append({"link_type": eintrag["link_type"], "link_to": eintrag["link_to"], "url": eintrag.get("url"), "hidden": 0})
	vorhanden = {z.get("link_to") for z in zeilen if z.get("link_type") == "Sidebar"}
	for name, icon in leisten:
		if name not in vorhanden and frappe.db.exists("Sidebar", name):
			zeilen.append({"link_type": "Sidebar", "link_to": name, "icon": icon, "title": name, "added": 1, "hidden": 0})
	if len(zeilen) != len(vorher):
		save_site_dock(app, zeilen)


def _app(app: str, ausblenden: set[str]):
	from frappe.desk.doctype.dock.dock import dock_key, get_site_dock, resolve_app_dock, save_site_dock

	# Ebene der App (was sie ausliefert), ohne Rechteprüfung: die Anordnung gilt für alle.
	basis = resolve_app_dock(app, upto="app", gated=False)
	if not basis:
		return
	vorher = get_site_dock(app)
	zeilen = [dict(z) for z in vorher]
	genannt = {dock_key(z) for z in zeilen}
	# Ohne Zeile in der Ebene der Site fiele ein Eintrag weg; neue Einträge der App kommen sichtbar ans Ende.
	for eintrag in basis:
		if dock_key(eintrag) not in genannt:
			zeilen.append({"link_type": eintrag["link_type"], "link_to": eintrag["link_to"], "url": eintrag.get("url"), "hidden": 0})
	for zeile in zeilen:
		if zeile.get("link_type") == "Sidebar" and zeile.get("link_to") in ausblenden:
			zeile["hidden"] = 1

	def stand(liste):
		return [(dock_key(z), int(z.get("hidden") or 0)) for z in liste]

	if stand(zeilen) != stand(vorher):
		save_site_dock(app, zeilen)
