"""BO-15: Mahnarten für Zahlungserinnerung, 1. und 2. Mahnung.

Legt nur Fehlendes an. Gebühr, Zinsen und Texte pflegt die Buchhaltung danach im Desk (Mahnart);
die Einrichtung überschreibt sie nicht. Vorschlag: ohne Gebühr und ohne Zinsen.
"""

import frappe

from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.mahnung import STUFEN

TEXTE = {
	"TC Zahlungserinnerung": (
		"<p>Sehr geehrte Damen und Herren,</p>"
		"<p>sicher ist es Ihnen entgangen: Die folgende Rechnung ist fällig und noch nicht bezahlt. "
		"Bitte überweisen Sie den offenen Betrag in den nächsten Tagen.</p>",
		"<p>Haben Sie inzwischen gezahlt, betrachten Sie dieses Schreiben bitte als gegenstandslos.</p>"
		"<p>Mit freundlichen Grüßen</p>",
	),
	"TC 1. Mahnung": (
		"<p>Sehr geehrte Damen und Herren,</p>"
		"<p>auf unsere Zahlungserinnerung ist bisher keine Zahlung eingegangen. "
		"Bitte überweisen Sie den offenen Betrag innerhalb von 14 Tagen.</p>",
		"<p>Haben Sie inzwischen gezahlt, betrachten Sie dieses Schreiben bitte als gegenstandslos.</p>"
		"<p>Mit freundlichen Grüßen</p>",
	),
	"TC 2. Mahnung": (
		"<p>Sehr geehrte Damen und Herren,</p>"
		"<p>trotz Zahlungserinnerung und 1. Mahnung ist der folgende Betrag weiterhin offen. "
		"Bitte überweisen Sie ihn innerhalb von 14 Tagen. Geht bis dahin keine Zahlung ein, "
		"stellen wir Ihren Zugang zu Träger Complete auf „nur lesen“ um. Ihre Daten bleiben vollständig "
		"lesbar und exportierbar.</p>",
		"<p>Haben Sie inzwischen gezahlt, betrachten Sie dieses Schreiben bitte als gegenstandslos.</p>"
		"<p>Mit freundlichen Grüßen</p>",
	),
}


def einrichten():
	company = firma()
	if not frappe.db.exists("Company", company):
		return
	sprache = "de" if frappe.db.exists("Language", "de") else None
	for titel in STUFEN:
		if frappe.db.exists("Dunning Type", {"dunning_type": titel, "company": company}):
			continue
		text, schluss = TEXTE[titel]
		frappe.get_doc(
			{
				"doctype": "Dunning Type",
				"dunning_type": titel,
				"company": company,
				"dunning_fee": 0,
				"rate_of_interest": 0,
				"is_default": 0,
				"dunning_letter_text": [
					{
						"language": sprache,
						"is_default_language": 1,
						"body_text": text,
						"closing_text": schluss,
					}
				],
			}
		).insert(ignore_permissions=True)
