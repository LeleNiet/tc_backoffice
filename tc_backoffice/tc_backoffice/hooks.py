app_name = "tc_backoffice"
app_title = "Träger Complete"
app_publisher = "Träger Complete"
app_description = "Backoffice Träger Complete: eigene Erweiterungen"
app_email = "noreply@traeger-complete.de"
app_license = "mit"

required_apps = ["frappe/erpnext"]

# Eigene Kachel auf dem Schreibtisch („Apps“), wie CRM und Helpdesk; führt in den Workspace „Träger Complete“.
add_to_apps_screen = [
	{
		"name": "tc_backoffice",
		"logo": "/assets/tc_backoffice/images/marke/app-symbol.svg",
		"title": "Träger Complete",
		"route": "/desk/traeger-complete",
	}
]

doc_events = {
	# BO-03: Debitorennummer für DATEV beim Anlegen und Speichern eines Kunden
	"Customer": {"validate": "tc_backoffice.einrichtung.debitoren.vergeben"},
	# BO-07: Abo-Modul fest eingestellt, Kündigung nur über die eigene App
	"Subscription": {
		"before_insert": "tc_backoffice.abo.vor_anlage",
		"before_validate": "tc_backoffice.abo.vor_pruefung",
		"validate": "tc_backoffice.abo.pruefen",
		"on_update": "tc_backoffice.abo.nach_speichern",
	},
	"Subscription Settings": {"validate": "tc_backoffice.abo.abo_einstellungen_pruefen"},
	"Sales Invoice": {
		"before_insert": "tc_backoffice.abo.rechnung_vor_anlage",
		"before_validate": "tc_backoffice.abo.rechnung_vor_pruefung",
		"before_submit": "tc_backoffice.abo.rechnung_vor_buchung",
	},
}

# BO-07: Standard-Knöpfe „Kündigen“ und „Neu starten“ am Abo ausblenden, eigener Knopf „Kündigen“
doctype_js = {"Subscription": "public/js/abo.js"}

scheduler_events = {
	"daily": ["tc_backoffice.abo.jahresvertraege_verlaengern"],
}
