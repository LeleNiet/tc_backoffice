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
	"Customer": {
		"validate": "tc_backoffice.einrichtung.debitoren.vergeben",
		# BO-05: HD-Kunde zu jedem Kunden
		"on_update": "tc_backoffice.support.kunde_abgleichen",
	},
	# BO-05: Vertrieb in Frappe CRM, Kontakte im Helpdesk
	"CRM Lead": {
		"before_insert": "tc_backoffice.vertrieb.lead_vor_anlage",
		"validate": "tc_backoffice.vertrieb.lead_pruefen",
		"after_insert": "tc_backoffice.vertrieb.lead_nach_anlage",
		"on_update": "tc_backoffice.vertrieb.lead_geaendert",
	},
	"CRM Deal": {
		# BO-14: „Gewonnen“ nur mit Unterschrift, Vertrag in der Stufe „Vertrag“ verschicken
		"validate": ["tc_backoffice.vertrieb.deal_pruefen", "tc_backoffice.vertrag.deal_pruefen"],
		"on_update": ["tc_backoffice.vertrieb.deal_geaendert", "tc_backoffice.vertrag.deal_geaendert"],
	},
	"Contact": {"validate": "tc_backoffice.support.kontakt_abgleichen"},
}

scheduler_events = {
	"cron": {
		# BO-08: fällige Aufträge an das Produkt
		"* * * * *": ["tc_backoffice.produkt.auftraege_abarbeiten"],
		# BO-14: Erinnerung an die Unterschrift, täglich um 9 Uhr Serverzeit
		"0 9 * * *": ["tc_backoffice.vertrag.erinnern"],
	},
}
