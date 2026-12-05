"""BO-03: Firma mit SKR04, Erlöskonten je Artikel, Artikel, Preisliste und Umsatzsteuer.

Quelle: docs/BACKOFFICE_PLAN.md, Preismodell und Buchhaltung. Kontennummern 4401 bis 4403 sind ein
Vorschlag und mit dem Steuerberater abzustimmen. UE-Preise laut Produktvision, zu bestätigen;
die Grundgebühr ist offen (offene Entscheidung 1) und wird nur als 0,00 € angelegt.
"""

import frappe
from frappe.utils import flt

KONTENPLAN = "SKR04 mit Kontonummern"
ARTIKELGRUPPE = "Träger Complete Leistungen"
PREISLISTE = "Standard Selling"
STEUERVORLAGE = "Umsatzsteuer 19 %"
STEUERSATZ = 19

# Artikel: Code, Name, Einheit, Erlöskonto (Nummer, Name), Vorschlagspreis netto in Euro
ARTIKEL = [
	("UE-BASIC", "UE Basic", "UE", ("4401", "Erlöse Nutzung UE 19 %"), 0.20),
	("UE-PREMIUM", "UE Premium", "UE", ("4401", "Erlöse Nutzung UE 19 %"), 0.30),
	("UE-ULTRA", "UE Ultra", "UE", ("4401", "Erlöse Nutzung UE 19 %"), 0.40),
	("GRUNDGEBUEHR", "Grundgebühr", "Monat", ("4402", "Erlöse Grundgebühr 19 %"), 0.00),
	("DATENUEBERNAHME", "Datenübernahme aus AZAV Pilot", "Nos", ("4403", "Erlöse Datenübernahme 19 %"), 1500.00),
]
KUNDENGRUPPE = "Bildungsträger"
GEBIET = "Germany"
PAKET_ARTIKEL = {"basic": "UE-BASIC", "premium": "UE-PREMIUM", "ultra": "UE-ULTRA"}


FIRMA_VORSCHLAG = "Träger Complete GmbH"
KUERZEL_VORSCHLAG = "TC"


def firma() -> str:
	"""Name der Firma aus den Einstellungen, sonst der Vorschlag."""
	return frappe.db.get_single_value("TC Einstellungen", "firma_name") or FIRMA_VORSCHLAG


def kuerzel() -> str:
	return frappe.db.get_single_value("TC Einstellungen", "firma_kuerzel") or KUERZEL_VORSCHLAG


def einrichten():
	_firma()
	_geschaeftsjahre()
	_einheiten()
	_konten()
	_artikel()
	_preise()
	_steuer()
	_kunden_vorgaben()


def _firma():
	name, abbr = firma(), kuerzel()
	if frappe.db.exists("Company", name):
		return
	if not frappe.is_setup_complete():
		from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

		ergebnis = setup_complete(
			{
				"language": "Deutsch",
				"country": "Germany",
				"timezone": "Europe/Berlin",
				"currency": "EUR",
				"company_name": name,
				"company_abbr": abbr,
				"chart_of_accounts": KONTENPLAN,
				"fy_start_date": "2026-01-01",
				"fy_end_date": "2026-12-31",
				"setup_demo": 0,
			}
		)
		if (ergebnis or {}).get("status") != "ok" or not frappe.db.exists("Company", name):
			frappe.throw(f"Grundeinrichtung fehlgeschlagen: {ergebnis}")
		return
	frappe.get_doc(
		{
			"doctype": "Company",
			"company_name": name,
			"abbr": abbr,
			"default_currency": "EUR",
			"country": "Germany",
			"chart_of_accounts": KONTENPLAN,
			"create_chart_of_accounts_based_on": "Standard Template",
		}
	).insert(ignore_permissions=True)


def _geschaeftsjahre():
	for jahr in (2026, 2027):
		name = str(jahr)
		if frappe.db.exists("Fiscal Year", name):
			fy = frappe.get_doc("Fiscal Year", name)
			if not any(c.company == firma() for c in fy.companies):
				fy.append("companies", {"company": firma()})
				fy.save(ignore_permissions=True)
			continue
		frappe.get_doc(
			{
				"doctype": "Fiscal Year",
				"year": name,
				"year_start_date": f"{jahr}-01-01",
				"year_end_date": f"{jahr}-12-31",
				"companies": [{"company": firma()}],
			}
		).insert(ignore_permissions=True)


def _einheiten():
	for uom, ganz in (("UE", 0), ("Monat", 1)):
		if not frappe.db.exists("UOM", uom):
			frappe.get_doc({"doctype": "UOM", "uom_name": uom, "must_be_whole_number": ganz}).insert(
				ignore_permissions=True
			)


def konto(nummer: str) -> str:
	"""Name eines Kontos der Firma über seine Nummer."""
	name = frappe.db.get_value("Account", {"company": firma(), "account_number": nummer}, "name")
	if not name:
		frappe.throw(f"Konto {nummer} fehlt in {firma()}")
	return name


def _konten():
	eltern = frappe.db.get_value(
		"Account", {"company": firma(), "account_number": "4400"}, "parent_account"
	)
	for _code, _name, _uom, (nummer, kontoname), _preis in ARTIKEL:
		if frappe.db.exists("Account", {"company": firma(), "account_number": nummer}):
			continue
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": kontoname,
				"account_number": nummer,
				"parent_account": eltern,
				"company": firma(),
				"root_type": "Income",
				"report_type": "Profit and Loss",
				"account_type": "Income Account",
				"is_group": 0,
			}
		).insert(ignore_permissions=True)


def _artikel():
	if not frappe.db.exists("Item Group", ARTIKELGRUPPE):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": ARTIKELGRUPPE, "parent_item_group": "All Item Groups"}
		).insert(ignore_permissions=True)
	for code, name, uom, (nummer, _k), _preis in ARTIKEL:
		if frappe.db.exists("Item", code):
			continue
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": name,
				"item_group": ARTIKELGRUPPE,
				"stock_uom": uom,
				"is_stock_item": 0,
				"is_sales_item": 1,
				"is_purchase_item": 0,
				"include_item_in_manufacturing": 0,
				"item_defaults": [{"company": firma(), "income_account": konto(nummer)}],
			}
		).insert(ignore_permissions=True)


def _preise():
	if not frappe.db.exists("Price List", PREISLISTE):
		frappe.get_doc(
			{"doctype": "Price List", "price_list_name": PREISLISTE, "currency": "EUR", "selling": 1}
		).insert(ignore_permissions=True)
	for code, _name, uom, _konto, preis in ARTIKEL:
		if frappe.db.exists("Item Price", {"item_code": code, "price_list": PREISLISTE}):
			continue
		frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": code,
				"price_list": PREISLISTE,
				"uom": uom,
				"price_list_rate": flt(preis, 2),
				"currency": "EUR",
			}
		).insert(ignore_permissions=True)


def _steuer():
	name = f"{STEUERVORLAGE} - {kuerzel()}"
	if frappe.db.exists("Sales Taxes and Charges Template", name):
		return
	frappe.get_doc(
		{
			"doctype": "Sales Taxes and Charges Template",
			"title": STEUERVORLAGE,
			"company": firma(),
			"is_default": 1,
			"taxes": [
				{
					"charge_type": "On Net Total",
					"account_head": konto("3806"),
					"description": "Umsatzsteuer 19 %",
					"rate": STEUERSATZ,
				}
			],
		}
	).insert(ignore_permissions=True)


def _kunden_vorgaben():
	"""Kundengruppe für Bildungsträger und Vorgaben für neue Kunden (Gruppe, Gebiet)."""
	if not frappe.db.exists("Customer Group", KUNDENGRUPPE):
		frappe.get_doc(
			{"doctype": "Customer Group", "customer_group_name": KUNDENGRUPPE, "parent_customer_group": "All Customer Groups"}
		).insert(ignore_permissions=True)
	einstellungen = frappe.get_single("Selling Settings")
	if not einstellungen.customer_group or not einstellungen.territory:
		einstellungen.customer_group = einstellungen.customer_group or KUNDENGRUPPE
		einstellungen.territory = einstellungen.territory or GEBIET
		einstellungen.save(ignore_permissions=True)
