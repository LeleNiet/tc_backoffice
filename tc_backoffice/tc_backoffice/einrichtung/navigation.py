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

import json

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


# Leisten und Workspace aus den Dateien der App, die nach jeder Aktualisierung genau so in der Datenbank stehen müssen.
# Dazu gehört `sidebar/helpdesk`: die Leiste des Moduls Helpdesk. Helpdesk liefert keine eigene, deshalb baute der Desk
# eine aus allen 27 HD-Masken (Nutzer 5.12.2026: „wieso so viele Punkte?“). Eine Leiste, die nach dem Modul heißt, ersetzt
# die errechnete; die Dateien von Helpdesk bleiben unberührt.
EIGENE_DATEIEN = ("sidebar", "workspace")
NICHT_VERGLEICHEN = {"name", "creation", "modified", "modified_by", "owner", "parent", "parentfield", "parenttype", "doctype", "idx", "docstatus"}


def einrichten():
	leisten_einlesen()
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


def leisten_einlesen() -> list[str]:
	"""Eigene Leisten und Workspaces genau wie in den Dateien der App in die Datenbank bringen.

	`bench migrate` liest eine Datei nur, wenn ihr Zeitstempel `modified` neuer ist als der Eintrag in der Datenbank.
	Auf dem Mac des Nutzers fehlte deshalb die Leiste „Traeger Complete“, und der Desk baute sie aus den alten
	Kurzbefehlen (5.12.2026). Hier wird jede Datei mit der Datenbank verglichen und bei einer Abweichung neu
	eingelesen, egal welcher Zeitstempel neuer ist. Gibt die Namen der neu eingelesenen Dokumente zurück."""
	if not frappe.db.exists("DocType", "Sidebar"):
		return []
	from frappe.modules.import_file import import_file_by_path, read_doc_from_file

	eingelesen = []
	dateien = _eigene_dateien()
	doppelt = _doppelte(dateien, read_doc_from_file)
	if doppelt:
		# Zwei Dateien für dieselbe Leiste: welche gilt, hinge an der Reihenfolge. Nichts davon einlesen und melden.
		frappe.log_error(title="Leiste doppelt in der App", message="\n".join(doppelt))
	for pfad in dateien:
		if pfad in doppelt:
			continue
		soll = read_doc_from_file(pfad)
		if soll.get("module") and not frappe.db.exists("Module Def", soll["module"]):
			continue  # Leiste einer App, die hier nicht installiert ist
		ist = frappe.get_doc(soll["doctype"], soll["name"]).as_dict() if frappe.db.exists(soll["doctype"], soll["name"]) else None
		if ist is not None and _abdruck(soll, ist) == _abdruck(soll, soll):
			continue
		import_file_by_path(pfad, force=True, ignore_version=True)
		eingelesen.append(f"{soll['doctype']} {soll['name']}")
	if eingelesen:
		frappe.db.commit()
		frappe.clear_cache()
	return eingelesen


def _doppelte(dateien: list[str], lesen) -> list[str]:
	"""Dateien, die dasselbe Dokument beschreiben wie eine andere (z. B. eine liegen gebliebene alte Kopie)."""
	je_name = {}
	for pfad in dateien:
		doc = lesen(pfad)
		je_name.setdefault((doc["doctype"], doc["name"]), []).append(pfad)
	return sorted(p for liste in je_name.values() if len(liste) > 1 for p in liste)


def _eigene_dateien() -> list[str]:
	import glob
	import os

	app = frappe.get_app_path("tc_backoffice")
	dateien = []
	for art in EIGENE_DATEIEN:
		dateien += glob.glob(os.path.join(app, "*", art, "*", "*.json")) + glob.glob(os.path.join(app, art, "*", "*.json"))
	return sorted(p for p in dateien if os.path.basename(os.path.dirname(p)) + ".json" == os.path.basename(p))


def _abdruck(soll: dict, doc: dict) -> dict:
	"""Was die Datei festlegt, in vergleichbarer Form (nur die Felder der Datei, Zahlen und leere Werte vereinheitlicht)."""

	def wert(v):
		# Leer, 0 und None gelten gleich (Frappe speichert eine leere Zahl als 0 oder gar nicht)
		if v in (None, "", 0):
			return ""
		if isinstance(v, bool | int | float):
			return float(v)
		v = str(v)
		if v[:1] in "[{":
			try:  # JSON-Felder (Inhalt des Workspace) inhaltlich vergleichen, nicht nach Schreibweise
				return json.dumps(json.loads(v), sort_keys=True, ensure_ascii=False)
			except ValueError:
				pass
		return v

	abdruck = {}
	for feld, v in soll.items():
		if feld in NICHT_VERGLEICHEN:
			continue
		if isinstance(v, list):
			spalten = sorted({k for zeile in v for k in zeile} - NICHT_VERGLEICHEN)
			abdruck[feld] = [tuple(wert(dict(z).get(k)) for k in spalten) for z in doc.get(feld) or []]
		else:
			abdruck[feld] = wert(doc.get(feld))
	return abdruck
