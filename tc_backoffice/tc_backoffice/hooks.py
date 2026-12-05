app_name = "tc_backoffice"
app_title = "Träger Complete"
app_publisher = "Träger Complete"
app_description = "Backoffice Träger Complete: eigene Erweiterungen"
app_email = "noreply@traeger-complete.de"
app_license = "mit"

required_apps = ["frappe/erpnext"]

# Eigene Kachel auf dem Schreibtisch („Apps“), wie CRM und Helpdesk. Der Workspace entsteht in BO-04.
add_to_apps_screen = [
	{
		"name": "tc_backoffice",
		"logo": "/assets/tc_backoffice/images/marke/app-symbol.svg",
		"title": "Träger Complete",
		"route": "/app/traeger-complete",
	}
]

doc_events = {
	# BO-03: Debitorennummer für DATEV beim Anlegen und Speichern eines Kunden
	"Customer": {"validate": "tc_backoffice.einrichtung.debitoren.vergeben"},
	# BO-17: Die Automatik bucht nie; Eingangsrechnungen aus Belegen nur nach Prüfung.
	"*": {"before_submit": "tc_backoffice.bank_belege.freigabe.nie_automatisch_buchen"},
	"Purchase Invoice": {
		"before_submit": "tc_backoffice.bank_belege.freigabe.eingangsrechnung_freigeben",
		"on_submit": "tc_backoffice.bank_belege.freigabe.eingangsrechnung_gebucht",
		"on_cancel": "tc_backoffice.bank_belege.freigabe.eingangsrechnung_storniert",
	},
	"Bank Transaction": {"on_submit": "tc_backoffice.bank_belege.zuordnung.nach_einreichen"},
	"TC Beleg": {"after_insert": "tc_backoffice.bank_belege.zuordnung.beleg_verknuepfen"},
}

# BO-17
doctype_js = {"Bank Transaction": "public/js/bank_transaction.js"}

scheduler_events = {
	"hourly": ["tc_backoffice.bank_belege.revolut.abrufen"],
}
