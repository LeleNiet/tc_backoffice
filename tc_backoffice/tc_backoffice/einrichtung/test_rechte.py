from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import PREISLISTE


def person(kurz: str, *profile: str) -> str:
	"""Testperson mit einem oder mehreren Rollenprofilen (erfundene Adressen)."""
	mail = f"tc-test-{kurz}@beispiel.invalid"
	user = frappe.get_doc("User", mail) if frappe.db.exists("User", mail) else frappe.new_doc("User")
	user.update({"email": mail, "first_name": f"Test {kurz}", "send_welcome_email": 0, "user_type": "System User"})
	user.set("role_profiles", [{"role_profile": p} for p in profile])
	user.flags.ignore_permissions = True
	user.save()
	return mail


def darf(user: str, doctype: str, art: str = "read") -> bool:
	return bool(frappe.has_permission(doctype, art, user=user))


class TestRechte(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.vertrieb = person("ae", "TC Vertrieb (AE)")
		cls.sdr = person("sdr", "TC SDR")
		cls.beides = person("sdr-ae", "TC SDR", "TC Vertrieb (AE)")
		cls.buchhaltung = person("buha", "TC Buchhaltung")
		cls.support = person("support", "TC Onboarding und Support")
		cls.gf1 = person("gf1", "TC Geschäftsführung")
		cls.gf2 = person("gf2", "TC Geschäftsführung")
		cls.stb = person("stb", "TC Steuerberater")
		cls.hr = person("hr", "TC HR")
		cls.ma = person("ma", "TC Mitarbeitende")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_profile_bringen_ihre_rollen(self):
		self.assertIn("TC Vertrieb", frappe.get_roles(self.vertrieb))
		self.assertIn("Sales User", frappe.get_roles(self.sdr))
		self.assertNotIn("TC Vertrieb", frappe.get_roles(self.sdr))

	def test_vertrieb_darf_preise_nicht_aendern(self):
		self.assertTrue(darf(self.vertrieb, "Item Price", "read"))
		self.assertFalse(darf(self.vertrieb, "Item Price", "write"))
		self.assertFalse(darf(self.vertrieb, "Price List", "write"))
		self.assertFalse(darf(self.vertrieb, "TC Preisaenderung", "create"))

	def test_vertrieb_angebote_und_kunden_aber_keine_buchung(self):
		self.assertTrue(darf(self.vertrieb, "Customer", "create"))
		self.assertTrue(darf(self.vertrieb, "Quotation", "create"))
		self.assertTrue(darf(self.vertrieb, "Sales Invoice", "read"))
		self.assertFalse(darf(self.vertrieb, "Sales Invoice", "submit"))
		self.assertFalse(darf(self.vertrieb, "Sales Invoice", "create"))

	def test_kein_massenexport_fuer_vertrieb_und_sdr(self):
		for user in (self.vertrieb, self.sdr, self.beides):
			for doctype in ("Customer", "CRM Lead", "CRM Deal", "Contact", "Quotation"):
				self.assertFalse(darf(user, doctype, "export"), f"{user} {doctype}")

	def test_sdr(self):
		self.assertTrue(darf(self.sdr, "CRM Lead", "create"))
		self.assertTrue(darf(self.sdr, "CRM Lead", "read"))
		self.assertTrue(darf(self.sdr, "Customer", "read"))
		self.assertFalse(darf(self.sdr, "Customer", "write"))
		self.assertFalse(darf(self.sdr, "Customer", "create"))
		self.assertFalse(darf(self.sdr, "Quotation", "read"))
		self.assertFalse(darf(self.sdr, "Sales Invoice", "read"))

	def test_mehrere_rollen_addieren_sich(self):
		"""Ein SDR, der auch AE ist, darf alles, was der AE darf."""
		rollen = frappe.get_roles(self.beides)
		self.assertIn("TC SDR", rollen)
		self.assertIn("TC Vertrieb", rollen)
		self.assertTrue(darf(self.beides, "Customer", "write"))
		self.assertTrue(darf(self.beides, "Quotation", "create"))
		self.assertFalse(darf(self.beides, "Item Price", "write"))

	def test_buchhaltung(self):
		self.assertTrue(darf(self.buchhaltung, "Sales Invoice", "submit"))
		self.assertTrue(darf(self.buchhaltung, "Payment Entry", "create"))
		self.assertFalse(darf(self.buchhaltung, "Item Price", "write"))
		self.assertFalse(darf(self.buchhaltung, "Price List", "write"))

	def test_onboarding_und_support(self):
		self.assertTrue(darf(self.support, "Customer", "write"))
		self.assertTrue(darf(self.support, "Project", "create"))
		self.assertTrue(darf(self.support, "Subscription", "read"))
		self.assertFalse(darf(self.support, "Subscription", "write"))
		self.assertFalse(darf(self.support, "Sales Invoice", "create"))
		self.assertFalse(darf(self.support, "Item Price", "write"))

	def test_rabatt_am_abo_nur_geschaeftsfuehrung(self):
		meta = frappe.get_meta("Subscription")
		self.assertEqual(meta.get_field("additional_discount_percentage").permlevel, 1)
		self.assertIn(1, meta.get_permlevel_access("write", user=self.gf1))
		self.assertNotIn(1, meta.get_permlevel_access("write", user=self.buchhaltung))
		self.assertIn(1, meta.get_permlevel_access("read", user=self.buchhaltung))

	def test_preisaenderung_mit_zweiter_person(self):
		antrag_von = self.gf1
		frappe.set_user(antrag_von)
		antrag = frappe.get_doc(
			{"doctype": "TC Preisaenderung", "artikel": "UE-PREMIUM", "preisliste": PREISLISTE, "preis_neu": 0.255, "begruendung": "Test"}
		).insert()
		self.assertEqual(Decimal(str(antrag.preis_alt)), Decimal("0.30"))
		self.assertRaises(frappe.ValidationError, antrag.submit)
		frappe.set_user(self.gf2)
		antrag = frappe.get_doc("TC Preisaenderung", antrag.name)
		antrag.submit()
		frappe.set_user("Administrator")
		preis = frappe.db.get_value("Item Price", {"item_code": "UE-PREMIUM", "price_list": PREISLISTE}, "price_list_rate")
		self.assertEqual(Decimal(str(preis)).quantize(Decimal("0.01")), Decimal("0.26"))
		self.assertEqual(frappe.db.get_value("TC Preisaenderung", antrag.name, "freigegeben_von"), self.gf2)

	def test_steuerberater_nur_lesen(self):
		self.assertTrue(darf(self.stb, "GL Entry", "read"))
		self.assertTrue(darf(self.stb, "Sales Invoice", "read"))
		self.assertFalse(darf(self.stb, "Sales Invoice", "write"))
		self.assertFalse(darf(self.stb, "Customer", "write"))
		self.assertIn("TC Steuerberater", [r.role for r in frappe.get_doc("Report", "DATEV").roles])

	def test_bericht_rolle_ohne_entwicklermodus(self):
		# Auf den Servern ist der Entwicklermodus aus; Standardberichte lassen sich dann nicht speichern.
		from tc_backoffice.einrichtung import rechte

		frappe.db.delete("Has Role", {"parenttype": "Report", "parent": "DATEV", "role": "TC Steuerberater"})
		with patch.dict(frappe.conf, {"developer_mode": 0}):
			rechte._berichte()
			rechte._berichte()
		rollen = [r.role for r in frappe.get_doc("Report", "DATEV").roles]
		self.assertEqual(rollen.count("TC Steuerberater"), 1)

	def test_hr_und_mitarbeitende_ohne_buchhaltung(self):
		self.assertTrue(darf(self.hr, "Employee", "write"))
		for user in (self.hr, self.ma):
			self.assertFalse(darf(user, "Sales Invoice", "read"))
			self.assertFalse(darf(user, "Customer", "read"))

	def test_einrichtung_wiederholbar(self):
		vorher = frappe.db.count("Custom DocPerm")
		einrichten()
		self.assertEqual(frappe.db.count("Custom DocPerm"), vorher)

	def test_oberflaeche(self):
		self.assertEqual(frappe.db.get_single_value("Website Settings", "app_name"), "Träger Complete")
		# Logo mit dunklem Schriftzug (weißer Grund); Dunkelmodus und Suche regelt kopfzeile.css
		for single in ("Website Settings", "Navbar Settings"):
			self.assertTrue(frappe.db.get_single_value(single, "app_logo").endswith("/logo-waagerecht-hell.svg"))
		self.assertTrue(frappe.db.get_single_value("Website Settings", "splash_image").endswith("/logo-gestapelt-hell.svg"))

	def test_insights_kachel_nur_mit_recht(self):
		from frappe.boot import get_app_data

		from tc_backoffice.einrichtung.oberflaeche import kacheln

		def sichtbar(user):
			frappe.set_user(user)
			try:
				bootinfo = frappe._dict(app_data=get_app_data())
				kacheln(bootinfo)
				return next(a for a in bootinfo.app_data if a["app_name"] == "insights")["on_apps_screen"]
			finally:
				frappe.set_user("Administrator")

		self.assertTrue(sichtbar("Administrator"))
		self.assertNotIn("Insights User", frappe.get_roles(self.ma))
		self.assertFalse(sichtbar(self.ma))

	def test_app_umschalter(self):
		"""CRM, Helpdesk und Lernen holen frappe.apps.get_apps unverändert; die Titel kommen über Übersetzungen."""
		from frappe.apps import get_apps

		frappe.local.lang = "de"
		titel = {a["name"]: a["title"] for a in get_apps()}
		self.assertEqual(titel["erpnext"], "ERP")
		self.assertEqual(titel["hrms"], "Personalwesen")
		self.assertEqual(titel["working_time"], "Arbeitszeit")
		self.assertEqual(titel["sipgate"], "sipgate")
		self.assertEqual(titel["tc_backoffice"], "App Control")
		self.assertFalse(frappe.get_hooks("override_whitelisted_methods", app_name="tc_backoffice"))

	def test_umschalter_symbole(self):
		"""Die Antwort von frappe.apps.get_apps trägt dieselben Symbole wie die Kacheln; andere Antworten bleiben gleich."""
		import json

		from frappe.apps import get_apps
		from werkzeug.test import EnvironBuilder
		from werkzeug.wrappers import Request, Response

		from tc_backoffice.einrichtung.oberflaeche import umschalter_symbole

		self.assertIn("tc_backoffice.einrichtung.oberflaeche.umschalter_symbole", frappe.get_hooks("after_request"))

		def antwort(pfad, inhalt):
			response = Response(json.dumps(inhalt), mimetype="application/json")
			umschalter_symbole(response=response, request=Request(EnvironBuilder(path=pfad, method="POST").get_environ()))
			return json.loads(response.get_data())

		apps = [dict(a) for a in get_apps()]
		self.assertTrue(next(a for a in apps if a["name"] == "working_time")["logo"].endswith("/working_time/img/logo.png"))
		for pfad, schluessel in (("/api/method/frappe.apps.get_apps", "message"), ("/api/v2/method/frappe.apps.get_apps", "data")):
			logos = {a["name"]: a["logo"] for a in antwort(pfad, {schluessel: apps})[schluessel]}
			self.assertTrue(logos["working_time"].endswith("/kachel-arbeitszeit.svg"))
			self.assertTrue(logos["sipgate"].endswith("/kachel-sipgate.svg"))
			self.assertTrue(logos["tc_backoffice"].endswith("/app-kachel.svg"))
			self.assertEqual(logos["erpnext"], next(a for a in apps if a["name"] == "erpnext")["logo"])
		# andere Aufrufe bleiben unberührt
		self.assertEqual(antwort("/api/method/frappe.client.get_list", {"message": apps}), {"message": apps})

	def test_kacheln(self):
		from frappe.boot import get_app_data

		from tc_backoffice.einrichtung.oberflaeche import KACHELN, kacheln

		KACHELN_TITEL = [k["app_title"] for k in KACHELN.values()]

		bootinfo = frappe._dict(app_data=get_app_data(), module_sidebars={"Traeger Complete": {"label": "Traeger Complete"}})
		kacheln(bootinfo)
		self.assertEqual(bootinfo.module_sidebars["Traeger Complete"]["label"], "App Control")
		schreibtisch = [a for a in bootinfo.app_data if a["on_apps_screen"]]
		titel = {a["app_name"]: a["app_title"] for a in schreibtisch}
		self.assertEqual(titel["erpnext"], "ERP")
		self.assertEqual(titel["hrms"], "Personalwesen")
		self.assertEqual(titel["frappe"], "System")
		self.assertEqual(titel["tc_backoffice"], "App Control")
		self.assertEqual(titel["raven"], "Raven")
		self.assertEqual(titel["insights"], "Insights")
		self.assertEqual(frappe.db.get_value("Workspace", "Traeger Complete", "title"), "App Control")
		self.assertFalse([t for t in titel.values() if "Frappe" in t or "ERPNext" in t])
		# der Desk übersetzt die Namen noch einmal: sie müssen auf Deutsch gleich bleiben
		from frappe.translate import get_all_translations

		de = get_all_translations("de")
		self.assertEqual({t: de.get(t, t) for t in KACHELN_TITEL}, {t: t for t in KACHELN_TITEL})
		logos = {a["app_name"]: a["app_logo_url"] for a in schreibtisch}
		self.assertTrue(logos["working_time"].endswith("/kachel-arbeitszeit.svg"))
		self.assertTrue(logos["sipgate"].endswith("/kachel-sipgate.svg"))
		self.assertTrue(logos["tc_backoffice"].endswith("/app-kachel.svg"))
		reihe = [a["app_name"] for a in sorted(schreibtisch, key=lambda a: a["sequence_id"])]
		self.assertEqual(
			reihe,
			["erpnext", "crm", "helpdesk", "tc_backoffice", "hrms", "working_time", "lms", "raven", "sipgate", "insights", "frappe"],
		)
		# alle Kachelsymbole verschieden
		self.assertEqual(len(set(map(str, logos.values()))), len(logos))
		self.assertTrue(frappe.db.exists("Workspace", "Traeger Complete"))
		self.assertTrue(frappe.db.exists("Module Profile", "TC Standard"))
