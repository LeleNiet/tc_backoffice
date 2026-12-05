"""BO-19: Ein- und Austritt. Nur erfundene Testpersonen (@beispiel.invalid)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today

from tc_backoffice import team
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.einrichtung.test_rechte import darf, person

STELLE = "TC Test Vertrieb"


def mitarbeiter(kurz: str, start, mail=True, stelle=STELLE, profile=(), austritt=None):
	geschlecht = frappe.get_all("Gender", pluck="name", limit=1)[0]
	doc = frappe.get_doc(
		{
			"doctype": "Employee",
			"first_name": "Test",
			"last_name": kurz,
			"gender": geschlecht,
			"date_of_birth": "1990-01-01",
			"date_of_joining": start,
			"relieving_date": austritt,
			"company": firma(),
			"status": "Active",
			"designation": stelle,
			"company_email": f"tc-team-{kurz}-{frappe.generate_hash(length=6)}@beispiel.invalid" if mail else None,
			"tc_rollenprofile": [{"rollenprofil": p} for p in profile],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def liste(employee: str, art: str):
	return team.checkliste(employee, art)


def zugaenge(doc) -> set[str]:
	return {p.zugang for p in doc.punkte if p.zugang}


def auto(doc):
	return next(p for p in doc.punkte if p.automatisch)


class TestTeam(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		if not frappe.db.exists("Designation", STELLE):
			frappe.get_doc(
				{"doctype": "Designation", "designation_name": STELLE, "tc_rollenprofile": [{"rollenprofil": "TC Vertrieb (AE)"}]}
			).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	# --- Einrichtung ---

	def test_einrichtung_zweimal_ohne_dubletten(self):
		vorher = frappe.db.count("TC Zugang")
		einrichten()
		self.assertEqual(frappe.db.count("TC Zugang"), vorher)
		self.assertGreaterEqual(vorher, 9)
		for doctype in ("Designation", "Employee"):
			self.assertTrue(frappe.get_meta(doctype).has_field("tc_rollenprofile"))
		self.assertEqual(frappe.db.get_value("Role Profile", "TC Technik und Betrieb", "tc_betreiber_stufe"), "Verwaltung")

	def test_werktage_vorher(self):
		# Montag 11.1.2027 minus 5 Werktage = Montag 4.1.2027; Mittwoch minus 5 = Mittwoch der Vorwoche
		self.assertEqual(team.werktage_vorher("2027-01-11", 5), getdate("2027-01-04"))
		self.assertEqual(team.werktage_vorher("2027-01-13", 5), getdate("2027-01-06"))
		self.assertEqual(team.werktage_vorher("2027-01-13", 0), getdate("2027-01-13"))

	# --- Eintritt ---

	def test_eintritt_checkliste_aus_rollenprofil_der_stelle(self):
		ma = mitarbeiter("ae", add_days(today(), 30))
		doc = liste(ma.name, "Eintritt")
		self.assertEqual(doc.status, "Offen")
		self.assertEqual(doc.rollenprofile, "TC Vertrieb (AE)")
		self.assertEqual(doc.betreiber_stufe, "")
		self.assertTrue({"Microsoft 365", "sipgate", "1Password"} <= zugaenge(doc))
		self.assertFalse({"GitHub", "Hetzner", "Betreiberkonto im Produkt", "Revolut-Karte"} & zugaenge(doc))
		self.assertFalse({"Geteilte Passwörter", "Deals und Tickets"} & zugaenge(doc), "nur beim Austritt")
		self.assertFalse(auto(doc).erledigt)
		self.assertFalse(frappe.db.get_value("Employee", ma.name, "user_id"), "Konto erst 5 Werktage vor dem Start")

	def test_konto_fuenf_werktage_vor_dem_start(self):
		start = add_days(today(), 30)
		ma = mitarbeiter("ae2", start)
		stichtag = team.werktage_vorher(start, 5)
		team.taeglich(heute=add_days(stichtag, -1))
		self.assertFalse(frappe.db.get_value("Employee", ma.name, "user_id"))

		team.taeglich(heute=stichtag)
		user = frappe.db.get_value("Employee", ma.name, "user_id")
		self.assertEqual(user, ma.company_email)
		konto = frappe.get_doc("User", user)
		self.assertTrue(konto.enabled)
		self.assertEqual([r.role_profile for r in konto.role_profiles], ["TC Vertrieb (AE)"])
		self.assertIn("TC Vertrieb", frappe.get_roles(user))
		self.assertNotIn("System Manager", frappe.get_roles(user))
		self.assertEqual(konto.module_profile, "TC Standard")
		self.assertFalse(konto.send_welcome_email)
		self.assertTrue(frappe.db.exists("User Permission", {"user": user, "allow": "Employee", "for_value": ma.name}))
		doc = liste(ma.name, "Eintritt")
		self.assertTrue(auto(doc).erledigt)
		self.assertEqual(doc.konto, user)

		team.taeglich(heute=add_days(stichtag, 1))
		self.assertEqual(frappe.db.count("User", {"name": user}), 1)

	def test_profil_mit_system_manager_nur_von_hand(self):
		ma = mitarbeiter("it", today(), profile=("TC Technik und Betrieb", "TC Mitarbeitende"))
		user = frappe.db.get_value("Employee", ma.name, "user_id")
		self.assertTrue(user, "Start heute: Konto sofort")
		self.assertNotIn("System Manager", frappe.get_roles(user))
		self.assertIn("TC Mitarbeitende", frappe.get_roles(user))
		doc = liste(ma.name, "Eintritt")
		self.assertIn("TC Technik und Betrieb", auto(doc).bemerkung)
		self.assertEqual(doc.betreiber_stufe, "Verwaltung")
		self.assertTrue({"GitHub", "Hetzner", "Betreiberkonto im Produkt"} <= zugaenge(doc))

	def test_ohne_firmenmail_kein_konto(self):
		ma = mitarbeiter("ohne-mail", today(), mail=False)
		self.assertFalse(frappe.db.get_value("Employee", ma.name, "user_id"))
		self.assertIn("Firmen-E-Mail", auto(liste(ma.name, "Eintritt")).bemerkung)

	def test_ohne_rollenprofil_kein_konto(self):
		ma = mitarbeiter("ohne-profil", today(), stelle=None)
		self.assertFalse(frappe.db.get_value("Employee", ma.name, "user_id"))
		self.assertIn("Rollenprofil", auto(liste(ma.name, "Eintritt")).bemerkung)

	# --- Austritt ---

	def test_austritt_heute_sperrt_sofort(self):
		ma = mitarbeiter("aus-heute", add_days(today(), -100))
		user = ma.reload().user_id
		self.assertTrue(frappe.db.get_value("User", user, "enabled"))

		ma.relieving_date = today()
		ma.save(ignore_permissions=True)
		self.assertFalse(frappe.db.get_value("User", user, "enabled"))
		doc = liste(ma.name, "Austritt")
		self.assertEqual(doc.stichtag, getdate(today()))
		self.assertTrue(auto(doc).erledigt)
		self.assertTrue({"Microsoft 365", "Geteilte Passwörter", "Deals und Tickets"} <= zugaenge(doc))
		passwoerter = next(p for p in doc.punkte if p.zugang == "Geteilte Passwörter")
		self.assertEqual(getdate(passwoerter.faellig), getdate(add_days(today(), 1)), "binnen 24 Stunden")

	def test_austritt_in_der_zukunft_sperrt_am_stichtag(self):
		ma = mitarbeiter("aus-spaeter", add_days(today(), -100))
		user = ma.reload().user_id
		austritt = add_days(today(), 10)
		ma.relieving_date = austritt
		ma.save(ignore_permissions=True)
		self.assertTrue(frappe.db.get_value("User", user, "enabled"))
		doc = liste(ma.name, "Austritt")
		self.assertFalse(auto(doc).erledigt)

		team.taeglich(heute=add_days(austritt, -1))
		self.assertTrue(frappe.db.get_value("User", user, "enabled"))
		team.taeglich(heute=austritt)
		self.assertFalse(frappe.db.get_value("User", user, "enabled"))
		self.assertTrue(auto(liste(ma.name, "Austritt")).erledigt)

	def test_sperre_nach_tagen_einstellbar(self):
		frappe.db.set_single_value("TC Einstellungen", "austritt_sperre_tage", 1)
		ma = mitarbeiter("aus-karenz", add_days(today(), -100))
		user = ma.reload().user_id
		ma.relieving_date = today()
		ma.save(ignore_permissions=True)
		self.assertTrue(frappe.db.get_value("User", user, "enabled"))
		team.taeglich(heute=add_days(today(), 1))
		self.assertFalse(frappe.db.get_value("User", user, "enabled"))
		frappe.db.set_single_value("TC Einstellungen", "austritt_sperre_tage", 0)

	def test_austrittsdatum_verschoben(self):
		ma = mitarbeiter("aus-verschoben", add_days(today(), -100))
		ma.relieving_date = add_days(today(), 10)
		ma.save(ignore_permissions=True)
		ma.relieving_date = add_days(today(), 20)
		ma.save(ignore_permissions=True)
		doc = liste(ma.name, "Austritt")
		self.assertEqual(doc.stichtag, getdate(add_days(today(), 20)))
		self.assertEqual(getdate(auto(doc).faellig), getdate(add_days(today(), 20)))
		self.assertEqual(frappe.db.count("TC Zugangscheckliste", {"mitarbeiter": ma.name, "art": "Austritt"}), 1)
		self.assertTrue(frappe.db.get_value("User", ma.reload().user_id, "enabled"))

	# --- Checkliste ---

	def test_checkliste_erledigt_und_einmalig(self):
		ma = mitarbeiter("liste", add_days(today(), -100))
		doc = liste(ma.name, "Eintritt")
		for punkt in doc.punkte:
			punkt.erledigt = 1
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "Erledigt")
		self.assertTrue(all(p.erledigt_von and p.erledigt_am for p in doc.punkte))
		doc.punkte[-1].erledigt = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "Offen")
		self.assertIsNone(doc.punkte[-1].erledigt_von)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "TC Zugangscheckliste", "art": "Eintritt", "mitarbeiter": ma.name}).insert(ignore_permissions=True)

	def test_rechte(self):
		it = person("team-it", "TC Technik und Betrieb")
		gf = person("team-gf", "TC Geschäftsführung")
		hr = person("team-hr", "TC HR")
		ae = person("team-ae", "TC Vertrieb (AE)")
		ma = person("team-ma", "TC Mitarbeitende")
		for user in (it, gf):
			self.assertTrue(darf(user, "TC Zugangscheckliste", "write"))
		self.assertTrue(darf(hr, "TC Zugangscheckliste", "read"))
		self.assertFalse(darf(hr, "TC Zugangscheckliste", "write"))
		for user in (ae, ma):
			self.assertFalse(darf(user, "TC Zugangscheckliste", "read"))
			self.assertFalse(darf(user, "TC Zugang", "read"))
		self.assertTrue(darf(it, "TC Zugang", "write"))
		self.assertFalse(darf(gf, "TC Zugang", "write"))
		for user in (gf, hr, ae, ma):
			self.assertFalse(darf(user, "TC Zugangscheckliste", "delete"))
