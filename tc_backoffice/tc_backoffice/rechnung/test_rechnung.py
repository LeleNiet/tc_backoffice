"""BO-06: Rechnungsformat, Zahlungswege, GiroCode, Formatprüfung und Einlesen von E-Rechnungen.

Alle Namen, Anschriften und Nummern sind erfunden. IBAN und Gläubiger-ID sind die Platzhalter
aus den Einstellungen bzw. Beispielwerte aus Normen.
"""

import unittest
from decimal import Decimal

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today

from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.einrichtung.rechnung import DRUCKVORLAGE
from tc_backoffice.rechnung import pruefziffern as pz
from tc_backoffice.rechnung.formate import debitorennummer
from tc_backoffice.rechnung.zahlung import LASTSCHRIFT, girocode_png, girocode_text

LEITWEG = "991-33333TEST-33"  # Test-Leitweg-ID der KoSIT, Prüfziffer gültig
MANDAT_IBAN = "DE02120300000000202051"  # Beispiel-IBAN aus Dokumentationen


def _cent(wert) -> Decimal:
	return Decimal(str(wert)).quantize(Decimal("0.01"))


def _adresse(titel, doctype, name, **extra):
	vorhanden = frappe.db.get_value("Address", {"address_title": titel}, "name")
	if vorhanden:
		return vorhanden
	return (
		frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": titel,
				"address_type": "Billing",
				"address_line1": "Musterstraße 1",
				"pincode": "10115",
				"city": "Berlin",
				"state": "Berlin",
				"country": "Germany",
				"email_id": "rechnung@example.org",
				"links": [{"link_doctype": doctype, "link_name": name}],
				**extra,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _kunde(name, **felder):
	# Kunden heißen KD-<Debitorennummer>: über den Kundennamen suchen
	vorhanden = frappe.db.get_value("Customer", {"customer_name": name})
	if vorhanden:
		doc = frappe.get_doc("Customer", vorhanden)
		doc.update(felder)
		doc.save(ignore_permissions=True)
	else:
		doc = frappe.get_doc(
			{"doctype": "Customer", "customer_name": name, "customer_type": "Company", **felder}
		)
		doc.insert(ignore_permissions=True)
	_adresse(f"{name} Rechnung", "Customer", doc.name)
	return doc


class TestPruefziffern(unittest.TestCase):
	def test_iban(self):
		self.assertTrue(pz.iban_gueltig("DE89 3704 0044 0532 0130 00"))
		self.assertFalse(pz.iban_gueltig("DE89370400440532013001"))
		self.assertFalse(pz.iban_gueltig("DE8937040044053201300"))

	def test_glaeubiger_id(self):
		self.assertTrue(pz.glaeubiger_id_gueltig("DE98ZZZ09999999999"))
		self.assertFalse(pz.glaeubiger_id_gueltig("DE98ZZZ09999999998"))

	def test_leitweg_id(self):
		self.assertTrue(pz.leitweg_id_gueltig("04011000-1234512345-06"))
		self.assertTrue(pz.leitweg_id_gueltig(LEITWEG))
		self.assertFalse(pz.leitweg_id_gueltig("04011000-1234512345-07"))
		self.assertFalse(pz.leitweg_id_gueltig("abc"))


class TestRechnung(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		company = frappe.get_doc("Company", firma())
		company.tax_id = company.tax_id or "DE123456789"
		company.phone_no = company.phone_no or "+49 30 1234567"
		company.email = company.email or "buchhaltung@example.org"
		company.save(ignore_permissions=True)
		cls.firmenanschrift = _adresse("TC Test Firmensitz", "Company", firma(), is_your_company_address=1)
		kontakt = frappe.db.get_value("Contact", {"first_name": "Rechnungsstelle Test"}, "name")
		if not kontakt:
			kontakt = (
				frappe.get_doc(
					{
						"doctype": "Contact",
						"first_name": "Rechnungsstelle Test",
						"email_ids": [{"email_id": "rechnung@example.org", "is_primary": 1}],
						"phone_nos": [{"phone": "+49 30 1234567", "is_primary_phone": 1}],
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		cls.kontakt = kontakt
		frappe.db.commit()
		# wkhtmltopdf lädt Stile über die Adresse der Site; im Container liefert sie der Dienst frontend.
		frappe.local.conf.host_name = "http://frontend:8080"

	def rechnung(self, kunde, menge=1234, preis=0.20, submit=True, **felder):
		si = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"customer": kunde,
				"company": firma(),
				"posting_date": today(),
				"set_posting_time": 1,
				"currency": "EUR",
				"company_address": self.firmenanschrift,
				"customer_address": frappe.db.get_value(
					"Address", {"address_title": f"{kunde} Rechnung"}, "name"
				),
				"company_contact_person": self.kontakt,
				"taxes_and_charges": frappe.db.get_value(
					"Sales Taxes and Charges Template", {"company": firma(), "is_default": 1}, "name"
				),
				"items": [{"item_code": "UE-BASIC", "qty": menge, "rate": preis}],
				**felder,
			}
		)
		si.set_missing_values()
		si.set_taxes()
		si.insert(ignore_permissions=True)
		if submit:
			si.submit()
		return si

	def assertFormatGeprueft(self, si):
		self.assertTrue(si.einvoice_is_correct, si.validation_errors)

	# --- Kunde ---

	def test_kunde_xrechnung_mit_leitweg_id(self):
		k = _kunde("Test Kreisvolkshochschule", tc_leitweg_id=LEITWEG.lower())
		self.assertEqual(k.tc_rechnungsformat, "XRechnung")
		self.assertEqual(k.einvoice_profile, "XRECHNUNG")
		self.assertEqual(k.tc_leitweg_id, LEITWEG)
		self.assertEqual(k.buyer_reference, LEITWEG)

	def test_kunde_ohne_leitweg_id_hat_kundennummer(self):
		k = _kunde("Test Bildungswerk Nord GmbH")
		self.assertTrue(debitorennummer(k))
		self.assertEqual(k.buyer_reference, debitorennummer(k))
		self.assertEqual(k.payment_terms, "Überweisung")

	def test_kunde_zugferd(self):
		k = _kunde("Test Akademie Süd GmbH", tc_rechnungsformat="ZUGFeRD")
		self.assertEqual(k.einvoice_profile, "EN 16931")

	def test_ungueltige_leitweg_id(self):
		with self.assertRaises(frappe.ValidationError):
			_kunde("Test Kreisverwaltung", tc_leitweg_id="991-33333TEST-34")

	# --- Überweisung und GiroCode ---

	def test_xrechnung_besteht_formatpruefung(self):
		k = _kunde("Test Kreisvolkshochschule", tc_leitweg_id=LEITWEG)
		si = self.rechnung(k.name)
		self.assertEqual(_cent(si.net_total), Decimal("246.80"))
		self.assertEqual(_cent(si.total_taxes_and_charges), Decimal("46.89"))
		self.assertEqual(_cent(si.grand_total), Decimal("293.69"))
		self.assertEqual(si.einvoice_profile, "XRECHNUNG")
		self.assertFormatGeprueft(si)
		xml = self.einvoice_xml(si)
		self.assertIn(f"<ram:BuyerReference>{LEITWEG}</ram:BuyerReference>", xml)
		self.assertIn("<ram:TypeCode>58</ram:TypeCode>", xml)
		self.assertIn("<ram:IBANID>DE89370400440532013000</ram:IBANID>", xml)
		self.assertIn(f"<ram:PaymentReference>{si.name}</ram:PaymentReference>", xml)
		self.assertIn("<ram:DuePayableAmount>293.69</ram:DuePayableAmount>", xml)
		# Beim Buchen hängt das XML an der Rechnung (Versand als Datei)
		self.assertTrue(
			frappe.db.exists(
				"File",
				{
					"attached_to_doctype": "Sales Invoice",
					"attached_to_name": si.name,
					"file_name": ("like", "%.xml"),
				},
			)
		)

	def einvoice_xml(self, si) -> str:
		from eu_einvoice.european_e_invoice.einvoice import get_einvoice

		return get_einvoice(si.name).decode()

	def test_girocode_inhalt(self):
		k = _kunde("Test Bildungswerk Nord GmbH")
		si = self.rechnung(k.name)
		self.assertEqual(
			girocode_text(si).split("\n"),
			[
				"BCD",
				"002",
				"1",
				"SCT",
				"COBADEFFXXX",
				firma(),
				"DE89370400440532013000",
				"EUR293.69",
				"",
				"",
				f"Rechnung {si.name}",
			],
		)
		png = girocode_png(si)
		self.assertTrue(png.startswith(b"\x89PNG"))

	def test_zugferd_pdf_besteht_formatpruefung(self):
		from eu_einvoice.european_e_invoice.einvoice import attach_xml_to_pdf
		from eu_einvoice.schematron import get_validation_errors
		from eu_einvoice.utils import EInvoiceProfile
		from facturx import get_xml_from_pdf, xml_check_xsd

		k = _kunde("Test Akademie Süd GmbH", tc_rechnungsformat="ZUGFeRD")
		si = self.rechnung(k.name)
		self.assertEqual(si.einvoice_profile, "EN 16931")
		self.assertFormatGeprueft(si)

		html = frappe.get_print("Sales Invoice", si.name, DRUCKVORLAGE)
		self.assertIn("GiroCode", html)
		self.assertIn("DE89 3704 0044 0532 0130 00", html)
		pdf = frappe.get_print("Sales Invoice", si.name, DRUCKVORLAGE, as_pdf=True)
		zugferd = attach_xml_to_pdf(si.name, pdf)
		_name, xml = get_xml_from_pdf(zugferd, check_xsd=False)
		self.assertTrue(xml, "Kein XML im PDF")
		self.assertTrue(xml_check_xsd(xml, flavor="factur-x", level="en16931"))
		fehler, _warnungen = get_validation_errors(xml.decode(), EInvoiceProfile.EN16931)
		self.assertFalse(fehler, fehler)

	# --- Lastschrift ---

	def test_lastschrift_mit_ankuendigung(self):
		k = _kunde(
			"Test Lastschrift Träger e. V.",
			tc_zahlungsweg=LASTSCHRIFT,
			tc_mandatsreferenz="TC-M-000001",
			tc_mandat_iban=MANDAT_IBAN,
		)
		self.assertEqual(k.payment_terms, "SEPA-Lastschrift")
		si = self.rechnung(k.name)
		self.assertTrue(si.tc_lastschrift)
		self.assertEqual(si.tc_mandatsreferenz, "TC-M-000001")
		self.assertEqual(getdate(si.tc_einzugstag), getdate(add_days(today(), 5)))
		self.assertIsNone(girocode_text(si))
		self.assertFormatGeprueft(si)
		xml = self.einvoice_xml(si)
		self.assertIn("<ram:TypeCode>59</ram:TypeCode>", xml)
		self.assertIn("<ram:DirectDebitMandateID>TC-M-000001</ram:DirectDebitMandateID>", xml)
		self.assertIn("<ram:CreditorReferenceID>DE98ZZZ09999999999</ram:CreditorReferenceID>", xml)
		self.assertIn(f"<ram:IBANID>{MANDAT_IBAN}</ram:IBANID>", xml)

		html = frappe.get_print("Sales Invoice", si.name, DRUCKVORLAGE)
		self.assertIn("SEPA-Lastschrift", html)
		self.assertIn("TC-M-000001", html)
		self.assertIn("DE98ZZZ09999999999", html)
		self.assertIn(frappe.utils.formatdate(si.tc_einzugstag, "dd.MM.yyyy"), html)
		self.assertNotIn("GiroCode", html)

	def test_lastschrift_ohne_mandat_bleibt_ueberweisung(self):
		k = _kunde("Test Ohne Mandat GmbH", tc_zahlungsweg=LASTSCHRIFT, tc_mandatsreferenz="")
		si = self.rechnung(k.name, submit=False)
		self.assertFalse(si.tc_lastschrift)
		self.assertTrue(girocode_text(si))

	def test_gutschrift_ohne_girocode(self):
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

		k = _kunde("Test Bildungswerk Nord GmbH")
		si = self.rechnung(k.name)
		gs = make_sales_return(si.name)
		gs.insert(ignore_permissions=True)
		self.assertIsNone(girocode_text(gs))
		self.assertIn("Rechnungskorrektur", frappe.get_print("Sales Invoice", gs.name, DRUCKVORLAGE, doc=gs))

	# --- Einstellungen ---

	def test_einstellungen_pruefen_iban_und_glaeubiger_id(self):
		e = frappe.get_single("TC Einstellungen")
		e.zahlung_iban = "DE89370400440532013001"
		with self.assertRaises(frappe.ValidationError):
			e.save()
		e.reload()
		e.glaeubiger_id = "DE98ZZZ09999999998"
		with self.assertRaises(frappe.ValidationError):
			e.save()
		e.reload()
		e.lastschrift_vorlauf_tage = 1
		with self.assertRaises(frappe.ValidationError):
			e.save()

	def test_iban_geht_ins_bankkonto(self):
		e = frappe.get_single("TC Einstellungen")
		alt = e.zahlung_iban
		try:
			e.zahlung_iban = MANDAT_IBAN
			e.save()
			self.assertTrue(
				frappe.db.exists(
					"Bank Account", {"company": firma(), "is_company_account": 1, "iban": MANDAT_IBAN}
				)
			)
		finally:
			e.reload()
			e.zahlung_iban = alt
			e.save()

	# --- Einlesen ---

	def einlesen(self, inhalt: bytes, dateiname: str):
		datei = frappe.get_doc(
			{"doctype": "File", "file_name": dateiname, "content": inhalt, "is_private": 1}
		).insert(ignore_permissions=True)
		imp = frappe.get_doc({"doctype": "E Invoice Import", "einvoice": datei.file_url, "company": firma()})
		imp.insert(ignore_permissions=True)
		return imp

	def test_xrechnung_einlesen(self):
		k = _kunde("Test Kreisvolkshochschule", tc_leitweg_id=LEITWEG)
		si = self.rechnung(k.name)
		imp = self.einlesen(self.einvoice_xml(si).encode(), "test-xrechnung.xml")
		self.assertTrue(imp.e_invoice_is_correct, imp.validation_errors)
		self.assertEqual(imp.id, si.name)
		self.assertEqual(imp.seller_name, firma())
		self.assertEqual(_cent(imp.grand_total), Decimal("293.69"))
		self.assertEqual(_cent(imp.tax_total), Decimal("46.89"))
		self.assertEqual(imp.payee_iban, "DE89370400440532013000")
		self.assertEqual(len(imp.items), 1)

	def test_zugferd_einlesen(self):
		from eu_einvoice.european_e_invoice.einvoice import attach_xml_to_pdf

		k = _kunde("Test Akademie Süd GmbH", tc_rechnungsformat="ZUGFeRD")
		si = self.rechnung(k.name, menge=10, preis=0.40)
		pdf = attach_xml_to_pdf(
			si.name, frappe.get_print("Sales Invoice", si.name, DRUCKVORLAGE, as_pdf=True)
		)
		imp = self.einlesen(pdf, "test-zugferd.pdf")
		self.assertTrue(imp.e_invoice_is_correct, imp.validation_errors)
		self.assertEqual(imp.id, si.name)
		self.assertEqual(_cent(imp.grand_total), Decimal("4.76"))
