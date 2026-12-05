from decimal import Decimal

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import (
	ARTIKEL,
	GEBIET,
	KUNDENGRUPPE,
	PREISLISTE,
	STEUERVORLAGE,
	firma,
	konto,
	kuerzel,
)


class TestEinrichtung(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def test_zweimal_ohne_dubletten(self):
		vorher = {
			dt: frappe.db.count(dt)
			for dt in ("Company", "Account", "Item", "Item Price", "Sales Taxes and Charges Template", "Fiscal Year")
		}
		einrichten()
		nachher = {dt: frappe.db.count(dt) for dt in vorher}
		self.assertEqual(vorher, nachher)

	def test_firma_mit_skr04(self):
		company = frappe.get_doc("Company", firma())
		self.assertEqual(company.abbr, kuerzel())
		self.assertEqual(company.default_currency, "EUR")
		self.assertEqual(company.country, "Germany")
		self.assertEqual(frappe.db.get_value("Account", {"company": firma(), "account_number": "1200"}, "root_type"), "Asset")
		self.assertEqual(frappe.db.get_value("Account", konto("3806"), "account_type"), "Tax")

	def test_erloeskonten_je_artikel(self):
		for code, _n, _u, (nummer, _k), _p in ARTIKEL:
			ertrag = frappe.db.get_value(
				"Item Default", {"parent": code, "company": firma()}, "income_account"
			)
			self.assertEqual(ertrag, konto(nummer), code)
			self.assertEqual(frappe.db.get_value("Account", ertrag, "root_type"), "Income")

	def test_artikel_und_preise_cent_genau(self):
		erwartet = {
			"UE-BASIC": Decimal("0.20"),
			"UE-PREMIUM": Decimal("0.30"),
			"UE-ULTRA": Decimal("0.40"),
			"GRUNDGEBUEHR": Decimal("0.00"),
			"DATENUEBERNAHME": Decimal("1500.00"),
		}
		for code, preis in erwartet.items():
			item = frappe.get_doc("Item", code)
			self.assertFalse(item.is_stock_item)
			self.assertTrue(item.is_sales_item)
			wert = frappe.db.get_value("Item Price", {"item_code": code, "price_list": PREISLISTE}, "price_list_rate")
			self.assertEqual(Decimal(str(wert)).quantize(Decimal("0.01")), preis, code)
		self.assertEqual(frappe.db.get_value("Item", "UE-BASIC", "stock_uom"), "UE")
		self.assertFalse(frappe.db.get_value("UOM", "UE", "must_be_whole_number"))

	def test_umsatzsteuer_19(self):
		vorlage = frappe.get_doc("Sales Taxes and Charges Template", f"{STEUERVORLAGE} - {kuerzel()}")
		self.assertTrue(vorlage.is_default)
		self.assertEqual(len(vorlage.taxes), 1)
		self.assertEqual(vorlage.taxes[0].rate, 19)
		self.assertEqual(vorlage.taxes[0].account_head, konto("3806"))

	def test_debitorennummern_zufaellig_und_fest(self):
		def kunde(name):
			return frappe.get_doc(
				{"doctype": "Customer", "customer_name": name, "customer_type": "Company", "customer_group": KUNDENGRUPPE, "territory": GEBIET}
			).insert(ignore_permissions=True)

		a, b = kunde("Testträger Eins"), kunde("Testträger Zwei")
		nr_a = next(z.debtor_creditor_number for z in a.accounts if z.company == firma())
		nr_b = next(z.debtor_creditor_number for z in b.accounts if z.company == firma())
		# Entscheidung 5.12.2026: zufällig statt fortlaufend, im DATEV-Bereich, Name KD-<Nummer>
		for kunde_, nr in ((a, nr_a), (b, nr_b)):
			self.assertTrue(10000 <= int(nr) <= 69999)
			self.assertEqual(kunde_.name, f"KD-{nr}")
			self.assertEqual(kunde_.tc_kundennummer, nr)
		self.assertNotEqual(nr_a, nr_b)
		a.customer_name = "Testträger Eins umbenannt"
		a.save(ignore_permissions=True)
		self.assertEqual(next(z.debtor_creditor_number for z in a.accounts if z.company == firma()), nr_a)

	def test_vorgaben_fuer_spaeter_hinzugekommene_einstellungen(self):
		from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import vorgaben_eintragen

		vorher = frappe.db.get_single_value("TC Einstellungen", "eintritt_vorlauf_werktage")
		try:
			frappe.db.delete("Singles", {"doctype": "TC Einstellungen", "field": "eintritt_vorlauf_werktage"})
			self.assertIn("eintritt_vorlauf_werktage", vorgaben_eintragen())
			self.assertEqual(frappe.db.get_single_value("TC Einstellungen", "eintritt_vorlauf_werktage"), 5)
			# Ein bewusst gesetzter Wert, auch 0, bleibt stehen
			frappe.db.set_single_value("TC Einstellungen", "eintritt_vorlauf_werktage", 0)
			self.assertNotIn("eintritt_vorlauf_werktage", vorgaben_eintragen())
			self.assertEqual(frappe.db.get_single_value("TC Einstellungen", "eintritt_vorlauf_werktage"), 0)
		finally:
			# Spätere Klassen committen (einrichten()); der Testwert darf nicht stehen bleiben
			frappe.db.set_single_value("TC Einstellungen", "eintritt_vorlauf_werktage", vorher)
			frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
