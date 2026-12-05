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
		# BO-09: Stand des Mandanten beim Öffnen auffrischen
		"onload": "tc_backoffice.abgleich.kunde_geoeffnet",
	},
	# BO-05: Vertrieb in Frappe CRM, Kontakte im Helpdesk
	"CRM Lead": {
		"before_insert": "tc_backoffice.vertrieb.lead_vor_anlage",
		"validate": "tc_backoffice.vertrieb.lead_pruefen",
		"after_insert": "tc_backoffice.vertrieb.lead_nach_anlage",
		"on_update": "tc_backoffice.vertrieb.lead_geaendert",
	},
	"CRM Deal": {
		"validate": "tc_backoffice.vertrieb.deal_pruefen",
		"on_update": "tc_backoffice.vertrieb.deal_geaendert",
	},
	"Contact": {"validate": "tc_backoffice.support.kontakt_abgleichen"},
	# BO-10: Laufzeitende ans Produkt, Zahlung hebt Zahlungsverzug auf
	"Subscription": {"on_update": "tc_backoffice.wechsel.abo_geaendert"},
	"Payment Entry": {"on_submit": "tc_backoffice.wechsel.zahlung_gebucht"},
}

scheduler_events = {
	"cron": {
		# BO-08: fällige Aufträge an das Produkt
		"* * * * *": ["tc_backoffice.produkt.auftraege_abarbeiten"],
		# BO-09: Abgleich aller Mandanten
		"*/5 * * * *": ["tc_backoffice.abgleich.abgleichen"],
	},
	# BO-10: Laufzeitende am Abo und im Produkt gleich halten
	"hourly": ["tc_backoffice.wechsel.laufzeiten_abgleichen"],
	"daily": ["tc_backoffice.abgleich.tagesstand", "tc_backoffice.wechsel.vertragsende_pruefen"],
}
