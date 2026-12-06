"""Befunde der Zweitprüfung vom 5.12.2026: Rechnung über die Datenübernahme bei Vertragsschluss, Freigabe
„Gutschrift ab Schwelle“, keine wartenden Aufträge aus der Installation, Startseite, Vorbelegungen wie im Produkt."""

from decimal import Decimal

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import abo, gutschrift, plattform, produkt
from tc_backoffice.einrichtung import apps, einrichten
from tc_backoffice.einrichtung import plattform as plattform_einrichtung
from tc_backoffice.einrichtung.test_rechte import person
from tc_backoffice.einrichtung.test_vertrieb import deal, vertrag_felder

EINSTELLUNGEN = ("gutschrift_freigabe_ab", "produkt_aktiv")


def gewonnen(kurz: str, **werte):
	d = deal(organization_name=f"Testträger {kurz}", email=f"gf@traeger-{kurz}.invalid")
	d.update({"status": "Demo", "tc_einwaende": "x", "tc_wettbewerber": "y", "tc_entscheidungsweg": "z"})
	d.save()
	d.update({"status": "Vertrag", **vertrag_felder(), "tc_kurzname": kurz, "tc_unterzeichner_email": f"gf@traeger-{kurz}.invalid", **werte})
	d.save()
	d.status = "Gewonnen"
	d.save()
	return d, frappe.db.get_value("Customer", {"tc_crm_deal": d.name}, "name")


def rechnungen_datenuebernahme(kunde: str) -> list:
	return [
		n
		for n in frappe.get_all("Sales Invoice", filters={"customer": kunde, "docstatus": ["<", 2]}, pluck="name")
		if frappe.db.exists("Sales Invoice Item", {"parent": n, "item_code": abo.DATENUEBERNAHME_ARTIKEL})
	]


class TestZweitpruefung(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.buchhaltung = person("zp-buch", "TC Buchhaltung")
		cls.gf = person("zp-gf", "TC Geschäftsführung")

	def setUp(self):
		self.vorher = {f: frappe.db.get_single_value("TC Einstellungen", f) for f in EINSTELLUNGEN}

	def tearDown(self):
		frappe.set_user("Administrator")
		for feld, wert in self.vorher.items():
			frappe.db.set_single_value("TC Einstellungen", feld, wert)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	# --- Datenübernahme (Plan, Preise: einmalig 1.500 €, eigene Rechnung mit Vertragsschluss) ---

	def test_datenuebernahme_eigene_rechnung_einmal_cent_genau(self):
		d, kunde = gewonnen("uebernahme", tc_datenuebernahme=1)  # Jahresvertrag: trotzdem ohne Nachlass
		namen = rechnungen_datenuebernahme(kunde)
		self.assertEqual(len(namen), 1)
		si = frappe.get_doc("Sales Invoice", namen[0])
		self.assertEqual(si.docstatus, 0, "Entwurf: die Buchhaltung prüft und bucht")
		self.assertEqual([(z.item_code, z.qty) for z in si.items], [(abo.DATENUEBERNAHME_ARTIKEL, 1)])
		self.assertEqual(Decimal(str(si.net_total)).quantize(Decimal("0.01")), Decimal("1500.00"))
		self.assertEqual(Decimal(str(si.grand_total)).quantize(Decimal("0.01")), Decimal("1785.00"))
		self.assertFalse(si.items[0].discount_percentage or si.items[0].discount_amount)
		self.assertFalse(si.get("subscription"), "nicht im Monatslauf")
		# Wiederholbar: weder ein zweiter Aufruf noch ein erneutes „Gewonnen“ erzeugt eine zweite Rechnung
		produkt.gewonnen(d)
		self.assertEqual(abo.datenuebernahme_berechnen(kunde), namen[0])
		self.assertEqual(rechnungen_datenuebernahme(kunde), namen)

	def test_ohne_datenuebernahme_keine_rechnung(self):
		d, kunde = gewonnen("ohne-uebernahme")
		self.assertEqual(rechnungen_datenuebernahme(kunde), [])

	# --- Freigabe „Gutschrift ab Schwelle“ (Plan, Rollen) ---

	def _korrektur(self, netto, **flags):
		doc = frappe.get_doc({"doctype": "Sales Invoice", "is_return": 1, "net_total": netto})
		doc.flags.update(flags)
		return doc

	def test_gutschrift_ab_schwelle_nur_geschaeftsfuehrung(self):
		self.assertEqual(Decimal(str(gutschrift.schwelle())), Decimal("500.00"), "Vorschlag in den Einstellungen")
		frappe.set_user(self.buchhaltung)
		gutschrift.vor_buchung(self._korrektur(-499.99))
		self.assertRaises(frappe.PermissionError, gutschrift.vor_buchung, self._korrektur(-500.00))
		self.assertRaises(frappe.PermissionError, gutschrift.vor_buchung, self._korrektur(-1234.56))
		# eine Rechnung ist keine Korrektur
		gutschrift.vor_buchung(frappe.get_doc({"doctype": "Sales Invoice", "is_return": 0, "net_total": 9000}))
		frappe.set_user(self.gf)
		gutschrift.vor_buchung(self._korrektur(-500.00))

	def test_gutschrift_ab_schwelle_braucht_zweite_person(self):
		"""Bestätigt am 5.12.2026: ab 500 € netto stimmt eine zweite Person zu. Wer anlegt, bucht nicht selbst."""
		frappe.set_user(self.gf)
		eigene = self._korrektur(-500.00)
		eigene.owner = self.gf
		self.assertRaises(frappe.PermissionError, gutschrift.vor_buchung, eigene)
		fremde = self._korrektur(-500.00)
		fremde.owner = self.buchhaltung
		gutschrift.vor_buchung(fremde)
		# unter der Schwelle bucht auch, wer angelegt hat
		klein = self._korrektur(-499.99)
		klein.owner = self.gf
		gutschrift.vor_buchung(klein)

	def test_gutschrift_schwelle_abschaltbar_und_lauf_bucht_als_system(self):
		frappe.set_user(self.buchhaltung)
		# Der Monatslauf bucht als System; ab der Schwelle hält ihn vorher die Prüfregel an (Freigabe im Lauf)
		gutschrift.vor_buchung(self._korrektur(-800, ignore_permissions=True))
		self.assertTrue(gutschrift.braucht_freigabe(self._korrektur(-800)))
		frappe.set_user("Administrator")
		frappe.db.set_single_value("TC Einstellungen", "gutschrift_freigabe_ab", 0)
		self.assertFalse(gutschrift.braucht_freigabe(self._korrektur(-800)))
		frappe.set_user(self.buchhaltung)
		gutschrift.vor_buchung(self._korrektur(-800))

	def test_gutschrift_hook_haengt_vor_der_nummer(self):
		vor_buchung = frappe.get_hooks("doc_events")["Sales Invoice"]["before_submit"]
		self.assertLess(vor_buchung.index("tc_backoffice.gutschrift.vor_buchung"), vor_buchung.index("tc_backoffice.nummern.endgueltige_nummer"))

	# --- Installation legt keine Aufträge ans Produkt an ---

	def test_erstanlage_der_installation_geht_nicht_ans_produkt(self):
		def offen():
			return frappe.db.count("TC Produktauftrag", {"art": ["in", ["pakete", "ki"]]})

		vorher = offen()
		for maske in ("TC Pakete", "TC KI Einstellungen"):
			doc = frappe.get_single(maske)
			# so speichert frappe.installer.init_singles jede Einzelmaske beim Installieren
			doc.flags.ignore_mandatory = True
			doc.flags.ignore_validate = True
			doc.save()
		self.assertEqual(offen(), vorher)

	# --- Vorbelegungen wie im Produkt ---

	def test_katalog_mit_prueferbereich(self):
		k = plattform.vorgabe()
		self.assertEqual((len(k["grundfunktionen"]), len(k["zusatzfunktionen"])), (20, 13))
		self.assertEqual(k["grundfunktionen"][-1], {"schluessel": "auditor_area", "name": "Prüferbereich"})

	def test_unberuehrte_vorgabe_folgt_dem_katalog(self):
		frappe.db.set_single_value("TC Einstellungen", "produkt_aktiv", 0)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		p = frappe.get_single("TC Pakete")
		p.set("grund", [z for z in p.grund if z.funktion != "auditor_area"])
		p.uebergabe = ""
		p.flags.tc_abgleich = True
		p.save(ignore_permissions=True)
		plattform.pakete_anlegen()
		p = frappe.get_single("TC Pakete")
		self.assertIn("auditor_area", [z.funktion for z in p.grund])
		# Gepflegte oder aus dem Produkt gelesene Pakete bleiben, wie sie sind
		p.set("grund", [z for z in p.grund if z.funktion != "auditor_area"])
		p.uebergabe = "Im Produkt"
		p.flags.tc_abgleich = True
		p.save(ignore_permissions=True)
		plattform.pakete_anlegen()
		self.assertNotIn("auditor_area", [z.funktion for z in frappe.get_single("TC Pakete").grund])
		frappe.db.set_single_value("TC Pakete", "uebergabe", "")
		plattform.pakete_anlegen()

	def test_fachquellen_wie_im_produkt(self):
		quellen = "gesetze-im-internet.de\narbeitsagentur.de\ndakks.de\nbmas.de\nbibb.de"
		self.assertEqual(frappe.get_meta("TC KI Einstellungen").get_field("fachquellen").default, quellen)
		vorher = {f: frappe.db.get_single_value("TC KI Einstellungen", f) for f in ("uebergabe", "fachquellen")}
		frappe.db.set_single_value("TC KI Einstellungen", {"uebergabe": "", "fachquellen": ""})
		plattform_einrichtung._fachquellen()
		self.assertEqual(frappe.db.get_single_value("TC KI Einstellungen", "fachquellen"), quellen)
		# gepflegt oder aus dem Produkt gelesen: bleibt, auch wenn die Liste leer ist
		frappe.db.set_single_value("TC KI Einstellungen", {"uebergabe": "Im Produkt", "fachquellen": ""})
		plattform_einrichtung._fachquellen()
		self.assertFalse(frappe.db.get_single_value("TC KI Einstellungen", "fachquellen"))
		frappe.db.set_single_value("TC KI Einstellungen", vorher)

	# --- Startseite und Listen ---

	def test_nach_der_anmeldung_auf_den_schreibtisch(self):
		from frappe.website.utils import get_role_home_page

		# so hinterlässt es die Installation von Helpdesk
		frappe.db.set_single_value("Portal Settings", "default_portal_home", "/helpdesk")
		frappe.db.set_value("Role", "HD Customer", "home_page", "/helpdesk")
		apps.einrichten()
		self.assertFalse(frappe.db.get_single_value("Portal Settings", "default_portal_home"))
		self.assertFalse(frappe.db.get_value("Role", "HD Customer", "home_page"))
		# Ohne Startseite an Rolle und Portal führt Frappe Mitarbeitende auf den Schreibtisch
		for user in ("Administrator", self.buchhaltung):
			frappe.set_user(user)
			self.assertIsNone(get_role_home_page(), user)

	def test_ticketarten_nur_deutsch(self):
		for name in ("Frage", "Fehler", "Rechnung", "Wunsch", "Kündigung"):
			self.assertTrue(frappe.db.exists("HD Ticket Type", name), name)
		for alt in ("Incident", "Bug", "Question"):
			self.assertTrue(not frappe.db.exists("HD Ticket Type", alt) or frappe.db.exists("HD Ticket", {"ticket_type": alt}), alt)
