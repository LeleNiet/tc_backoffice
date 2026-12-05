"""BO-16: Mandatsseite für die SEPA-Lastschrift. Aufbau und Aussehen von Frappe (templates/web.html);
die IBAN gibt der Kunde nur im Fenster von Revolut ein, sie berührt dieses System nie."""

import frappe
from frappe import _

from tc_backoffice import lastschrift
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import dienst_aktiv, einstellungen

no_cache = 1
FENSTER = {
	"prod": "https://merchant.revolut.com/embed.js",
	"sandbox": "https://sandbox-merchant.revolut.com/embed.js",
}


def get_context(context):
	context.no_cache = 1
	context.no_breadcrumbs = 1
	context.show_sidebar = 0
	context.title = _("SEPA-Lastschrift einrichten")
	context.metatags = {"robots": "noindex, nofollow"}
	schluessel = frappe.form_dict.get("schluessel")
	mandat = lastschrift.mandat_zum_link(schluessel) if dienst_aktiv("revolut_lastschrift") else None
	if not dienst_aktiv("revolut_lastschrift"):
		context.zustand = "aus"
	elif not mandat:
		context.zustand = "ungueltig"
	elif mandat.status in (lastschrift.ERTEILT, lastschrift.AKTIV):
		context.zustand = "erteilt"
	elif mandat.status in (lastschrift.ANGEFRAGT, lastschrift.MANDAT_FEHLGESCHLAGEN):
		context.zustand = "offen"
	else:
		context.zustand = "ungueltig"
	e = einstellungen()
	modus = e.get("revolut_widget_modus") or "prod"
	context.update(
		{
			"schluessel": schluessel if context.zustand == "offen" else "",
			"kunde": frappe.db.get_value("Customer", mandat.kunde, "customer_name") if mandat else "",
			"empfaenger": lastschrift._empfaenger(),
			"glaeubiger_id": e.glaeubiger_id,
			"betrag": frappe.format(e.mandat_betrag, {"fieldtype": "Currency", "options": "EUR"}),
			"oeffentlicher_schluessel": e.get("revolut_oeffentlicher_schluessel") or "",
			"modus": modus,
			"fenster_skript": FENSTER.get(modus, FENSTER["prod"]),
		}
	)
	return context
