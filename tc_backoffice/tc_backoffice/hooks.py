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
	# BO-06: Rechnungsformat und Zahlungsweg (nach der Debitorennummer, sie ist die Käuferreferenz)
	"Customer": {
		"validate": [
			"tc_backoffice.einrichtung.debitoren.vergeben",
			"tc_backoffice.rechnung.formate.kunde_pruefen",
			"tc_backoffice.rechnung.zahlung.kunde_zahlungsweg",
		]
	},
	# BO-06: Lastschrift und Einzugstag vor der Prüfung der E-Rechnung festhalten; die E-Rechnung über
	# den öffentlichen Hook der App eu_einvoice ergänzen
	"Sales Invoice": {
		"before_validate": "tc_backoffice.rechnung.zahlung.rechnung_zahlungsweg",
		"after_einvoice_generation": "tc_backoffice.rechnung.zahlung.einvoice_ergaenzen",
	},
	# BO-06: IBAN und Gläubiger-ID prüfen, Bankverbindung in das Bankkonto der Firma übernehmen
	"TC Einstellungen": {
		"validate": "tc_backoffice.rechnung.zahlung.einstellungen_pruefen",
		"on_update": "tc_backoffice.rechnung.zahlung.einstellungen_uebernehmen",
	},
}

# BO-06: Zahlungsblock und GiroCode für die Druckvorlage „TC Rechnung“
jinja = {
	"methods": [
		"tc_backoffice.rechnung.zahlung.zahlungsangaben",
	],
}
