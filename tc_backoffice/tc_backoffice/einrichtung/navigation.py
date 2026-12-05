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


def einrichten():
	if not frappe.db.exists("DocType", "Dock"):
		return
	for app, eintraege in AUSGEBLENDET.items():
		if app in frappe.get_installed_apps():
			_app(app, set(eintraege))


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
