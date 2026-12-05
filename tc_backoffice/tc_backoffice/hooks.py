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
	# BO-19: Checklisten und Frappe-Konto beim Ein- und Austritt
	"Employee": {"on_update": "tc_backoffice.team.mitarbeiter_gespeichert"},
}

scheduler_events = {
	"cron": {
		# BO-19: kurz nach Mitternacht Konten zum Eintritt anlegen und zum Austritt sperren
		"5 0 * * *": ["tc_backoffice.team.taeglich"],
	},
}
