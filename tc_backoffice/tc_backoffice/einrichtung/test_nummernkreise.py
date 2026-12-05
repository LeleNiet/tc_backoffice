"""Nummernkreise (Entscheidung 5.12.2026): Serien, vorläufige Entwurfsnummer, endgültige Nummer beim
Buchen, zufällige Startwerte je Jahr, zufällige Kundennummer KD-#####."""

import re

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate, today

from tc_backoffice import nummern
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.einrichtung.nummernkreise import REGELN, SERIEN

RE = re.compile(r"^RE-\d{2}-\d{6}$")
RK = re.compile(r"^RK-\d{2}-\d{6}$")


def kunde(name: str) -> str:
	return frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_type": "Company"}).insert(ignore_permissions=True).name


def entwurf(kunde_: str, menge=10, preis=1.5):
	si = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"customer": kunde_,
			"company": firma(),
			"posting_date": today(),
			"set_posting_time": 1,
			"items": [{"item_code": "UE-BASIC", "qty": menge, "rate": preis}],
		}
	)
	si.set_missing_values()
	si.set_taxes()
	si.flags.ignore_permissions = True
	return si.insert()


def zaehler(schluessel: str) -> int | None:
	wert = frappe.db.sql("select current from tabSeries where name = %s", schluessel)
	return wert[0][0] if wert else None


class TestNummernkreise(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.kunde = kunde("Testträger Nummernkreise")
		frappe.db.commit()

	def test_serien_eingestellt(self):
		for doctype, serie in SERIEN.items():
			if frappe.db.exists("DocType", doctype):
				self.assertEqual(frappe.get_meta(doctype).get_field("naming_series").default, serie, doctype)
		for doctype, regel in REGELN.items():
			self.assertEqual(frappe.get_meta(doctype).autoname, regel, doctype)
		self.assertEqual(frappe.db.get_single_value("Selling Settings", "cust_master_name"), "Auto Name")

	def test_entwurf_vorlaeufig_buchen_endgueltig(self):
		si = entwurf(self.kunde)
		self.assertTrue(si.name.startswith("ENTW-"), si.name)
		entwurfsname = si.name
		si.submit()
		self.assertRegex(si.name, RE)
		self.assertFalse(frappe.db.exists("Sales Invoice", entwurfsname))
		gebucht = frappe.get_doc("Sales Invoice", si.name)
		self.assertEqual(gebucht.docstatus, 1)
		self.assertEqual(len(gebucht.items), 1)
		self.assertTrue(frappe.get_all("GL Entry", filters={"voucher_no": si.name}))
		self.assertFalse(frappe.get_all("GL Entry", filters={"voucher_no": entwurfsname}))
		self.assertEqual(frappe.db.get_value("Payment Ledger Entry", {"voucher_no": si.name}, "against_voucher_no"), si.name)
		# Zufälliger Startwert: die erste Nummer eines Jahres liegt im Bereich 100000 bis 500000
		self.assertGreaterEqual(int(si.name[-6:]), nummern.START_VON)

	def test_geloeschter_entwurf_hinterlaesst_keine_luecke(self):
		erste = entwurf(self.kunde)
		erste.submit()
		weg = entwurf(self.kunde)
		frappe.delete_doc("Sales Invoice", weg.name, ignore_permissions=True)
		zweite = entwurf(self.kunde)
		zweite.submit()
		self.assertEqual(int(zweite.name[-6:]), int(erste.name[-6:]) + 1)

	def test_korrektur_bekommt_rk(self):
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

		si = entwurf(self.kunde)
		si.submit()
		rk = make_sales_return(si.name)
		rk.flags.ignore_permissions = True
		rk.insert()
		self.assertTrue(rk.name.startswith("ENTW-"), "auch die Korrektur ist zuerst vorläufig")
		rk.submit()
		self.assertRegex(rk.name, RK)
		self.assertEqual(rk.return_against, si.name)

	def test_startwerte_je_jahr_einmal_und_protokolliert(self):
		jahr = 2041
		gesetzt = nummern.startwerte_setzen(heute=f"{jahr}-12-03")
		for praefix in ("RE-", "RK-", "AN-", "MA-", "AB-", "TK-", "LS-"):
			for j in (jahr, jahr + 1):
				schluessel = f"{praefix}{j % 100:02d}-"
				start = zaehler(schluessel) + 1
				self.assertTrue(nummern.START_VON <= start <= nummern.START_BIS, schluessel)
				eintrag = frappe.get_all("TC Startwert", filters={"serie": schluessel}, fields=["jahr", "startwert"])
				self.assertEqual([(e.jahr, e.startwert) for e in eintrag], [(j, start)], schluessel)
		self.assertIn(f"RE-{(jahr + 1) % 100:02d}-", gesetzt, "ab Dezember auch das Folgejahr")
		# Ein zweiter Lauf ändert nichts, auch keinen schon benutzten Zähler
		self.assertEqual(nummern.startwerte_setzen(heute=f"{jahr}-12-04"), {})
		frappe.db.rollback()

	def test_vor_dezember_kein_folgejahr(self):
		nummern.startwerte_setzen(heute="2043-11-30")
		self.assertIsNotNone(zaehler("RE-43-"))
		self.assertIsNone(zaehler("RE-44-"))
		frappe.db.rollback()

	def test_startwerte_unterscheiden_sich(self):
		werte = {nummern.startwert_setzen(f"XX{i}-45-", 2045) for i in range(10)}
		self.assertGreater(len(werte), 1, "zufällig, nicht fest")
		frappe.db.rollback()

	def test_startwert_verlauf_nur_anhaengen(self):
		nummern.startwert_setzen("XY-46-", 2046)
		eintrag = frappe.get_last_doc("TC Startwert", filters={"serie": "XY-46-"})
		eintrag.startwert = 1
		self.assertRaises(frappe.ValidationError, eintrag.save)
		self.assertRaises(frappe.ValidationError, eintrag.delete)
		frappe.db.rollback()

	def test_kunde_kd_mit_zufaelliger_debitorennummer(self):
		k = frappe.get_doc("Customer", kunde("Testträger KD"))
		nummer = k.tc_kundennummer
		self.assertEqual(k.name, f"KD-{nummer}")
		self.assertTrue(10000 <= int(nummer) <= 69999)
		self.assertEqual(next(z.debtor_creditor_number for z in k.accounts if z.company == firma()), nummer)
		from tc_backoffice.produkt import kundennummer

		self.assertEqual(kundennummer(k.name), nummer, "Produkt und DATEV bekommen nur die Zahl")

	def test_kunde_mit_vorgegebener_nummer_behaelt_sie(self):
		frei = str(nummern.zufaellige_kundennummer(firma()))
		k = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": "Testträger vorgegeben",
				"customer_type": "Company",
				"accounts": [{"company": firma(), "debtor_creditor_number": frei}],
			}
		).insert(ignore_permissions=True)
		self.assertEqual((k.name, k.tc_kundennummer), (f"KD-{frei}", frei))

	def test_weitere_belege(self):
		from tc_backoffice import abo

		k = kunde("Testträger Abo Nummer")
		self.assertRegex(abo.abo_anlegen(k, "Basic", startdatum="2027-01-01"), r"^AB-\d{2}-\d{6}$")
		jahr = getdate(today()).year % 100
		for doctype, praefix in (("Dunning", "MA"), ("Payment Entry", "ZE"), ("Quotation", "AN")):
			self.assertTrue(
				frappe.get_meta(doctype).get_field("naming_series").default.startswith(f"{praefix}-.YY.-"), doctype
			)
		self.assertIsNotNone(zaehler(f"RE-{jahr:02d}-"), "Startwert des laufenden Jahres gesetzt")
