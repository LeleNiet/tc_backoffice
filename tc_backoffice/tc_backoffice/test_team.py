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


def aufgaben(doc) -> set[str]:
	return {p.aufgabe for p in doc.punkte}


def punkt(doc, anfang: str):
	return next(p for p in doc.punkte if p.aufgabe.startswith(anfang))


def gewaehlt(doc) -> list[str]:
	return [z.vorlage for z in doc.vorlagenwahl]


def hat(doc, anfang: str) -> bool:
	return any(p.aufgabe.startswith(anfang) for p in doc.punkte)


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
		vorher = frappe.db.count("TC Checklistenvorlage")
		einrichten()
		self.assertEqual(frappe.db.count("TC Checklistenvorlage"), vorher)
		self.assertGreaterEqual(vorher, 8)
		self.assertTrue(frappe.db.get_value("TC Checklistenvorlage", "Alle Mitarbeitenden", "fuer_alle"))
		self.assertEqual(frappe.db.get_value("TC Checklistenvorlage", {"rollenprofil": "TC SDR"}), "SDR")
		self.assertFalse(frappe.db.exists("DocType", "TC Zugang"))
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
		self.assertEqual(gewaehlt(doc), ["Alle Mitarbeitenden", "Vertrieb (AE)"])
		for anfang in ("Arbeitsvertrag", "Verpflichtung auf Vertraulichkeit", "Laptop ausgeben", "Konto und Postfach in Microsoft 365", "Gebiet und Kundenliste"):
			self.assertTrue(hat(doc, anfang), anfang)
		for anfang in ("Zur Organisation in GitHub", "Betreiberkonto", "Revolut-Karte"):
			self.assertFalse(hat(doc, anfang), anfang)
		self.assertFalse(hat(doc, "Arbeitszeugnis") or hat(doc, "Geteilte Passwörter"), "nur beim Austritt")
		laptop = punkt(doc, "Laptop ausgeben")
		self.assertEqual(laptop.bereich, "Geräte und Schlüssel")
		self.assertEqual(laptop.vorlage, "Alle Mitarbeitenden")
		self.assertTrue(laptop.aufgabe_austritt.startswith("Laptop zurücknehmen"))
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
		self.assertIn("Technik und Betrieb", gewaehlt(doc))
		for anfang in ("Zur Organisation in GitHub", "Zugang zum Hetzner-Projekt", "Betreiberkonto", "Eigenes Admin-Konto"):
			self.assertTrue(hat(doc, anfang), anfang)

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
		self.assertEqual(doc.eintritt, liste(ma.name, "Eintritt").name)
		for anfang in ("Laptop zurücknehmen", "Konto in Microsoft 365 sperren", "Offene Deals und Tickets", "Abmeldung zum Austrittsdatum"):
			self.assertTrue(hat(doc, anfang), anfang)
		self.assertEqual(getdate(punkt(doc, "Geteilte Passwörter").faellig), getdate(add_days(today(), 1)), "binnen 24 Stunden")
		self.assertEqual(getdate(punkt(doc, "Arbeitszeugnis").faellig), getdate(add_days(today(), 14)))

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
		self.assertTrue(darf(hr, "TC Zugangscheckliste", "write"), "HR: Ein- und Austritt (Plan)")
		for user in (it, gf, hr):
			self.assertTrue(darf(user, "TC Checklistenvorlage", "write"))
		for user in (ae, ma):
			self.assertFalse(darf(user, "TC Zugangscheckliste", "read"))
			self.assertFalse(darf(user, "TC Checklistenvorlage", "read"))
		for user in (gf, hr, ae, ma):
			self.assertFalse(darf(user, "TC Zugangscheckliste", "delete"))

	# --- Persönliche Liste und Austritt aus genau dieser Liste ---

	def test_austritt_aus_der_persoenlichen_eintrittsliste(self):
		ma = mitarbeiter("persoenlich", add_days(today(), -100))
		eintritt = liste(ma.name, "Eintritt")
		# je Person anpassen: Laptop gibt es hier nicht, dafür Bildschirm und Diensthandy
		eintritt.punkte = [p for p in eintritt.punkte if not p.aufgabe.startswith("Laptop ausgeben")]
		eintritt.append("punkte", {"bereich": "Geräte und Schlüssel", "aufgabe": "Zweiten Bildschirm ausgeben.", "verantwortlich": "TC Technik"})
		eintritt.append(
			"punkte",
			{"bereich": "Geräte und Schlüssel", "aufgabe": "Diensthandy ausgeben.", "aufgabe_austritt": "Diensthandy zurücknehmen.", "verantwortlich": "TC Technik"},
		)
		for p in eintritt.punkte:
			p.erledigt = int(not p.aufgabe.startswith("Nebenstelle"))
		eintritt.save(ignore_permissions=True)

		ma.reload()
		ma.relieving_date = add_days(today(), 30)
		ma.save(ignore_permissions=True)
		austritt = liste(ma.name, "Austritt")
		self.assertIn("Rückgängig machen: Zweiten Bildschirm ausgeben.", aufgaben(austritt))
		self.assertIn("Diensthandy zurücknehmen.", aufgaben(austritt))
		self.assertFalse(hat(austritt, "Laptop zurücknehmen"), "aus der persönlichen Liste entfernt")
		self.assertEqual(punkt(austritt, "Nebenstelle in sipgate sperren").bemerkung, "Beim Eintritt nicht erledigt.")
		self.assertIsNone(punkt(austritt, "Konto in Microsoft 365 sperren").bemerkung)
		self.assertTrue(hat(austritt, "Arbeitszeugnis"), "allgemeine Austrittspunkte der Vorlage")
		self.assertFalse(hat(austritt, "Datenschutz-Schulung"), "ohne Aufgabe beim Austritt")
		self.assertEqual(len(aufgaben(austritt)), len(austritt.punkte), "keine doppelten Punkte")

	def test_checkliste_von_hand_aus_den_vorlagen(self):
		ma = mitarbeiter("von-hand", add_days(today(), -100))
		frappe.delete_doc("TC Zugangscheckliste", liste(ma.name, "Eintritt").name, ignore_permissions=True, force=True)
		doc = frappe.get_doc({"doctype": "TC Zugangscheckliste", "art": "Austritt", "mitarbeiter": ma.name}).insert(ignore_permissions=True)
		self.assertFalse(doc.eintritt)
		self.assertTrue(hat(doc, "Laptop zurücknehmen"), "ohne Eintrittsliste alle Austrittspunkte der Vorlagen")
		self.assertTrue(hat(doc, "Kunden und offene Angebote neu zuweisen"), "Vorlage der Rolle Vertrieb")
		self.assertFalse(hat(doc, "Gebiet und Kundenliste zuweisen"), "nur beim Eintritt")

	def test_eine_vorlage_je_rolle(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{"doctype": "TC Checklistenvorlage", "vorlage": "Zweite SDR", "rollenprofil": "TC SDR", "punkte": [
					{"bereich": "Übergabe", "aufgabe_eintritt": "Test.", "verantwortlich": "TC HR"}]}
			).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{"doctype": "TC Checklistenvorlage", "vorlage": "Ohne Aufgabe", "fuer_alle": 1, "punkte": [
					{"bereich": "Übergabe", "verantwortlich": "TC HR"}]}
			).insert(ignore_permissions=True)

	def test_checklisten_am_mitarbeiter_und_im_personalwesen(self):
		from frappe.desk.doctype.dock.dock import resolve_app_dock

		self.assertEqual(frappe.get_hooks("doctype_js", app_name="tc_backoffice")["Employee"], ["public/js/mitarbeiter.js"])
		leiste = resolve_app_dock("hrms", upto="site", gated=False)
		eintrag = next(z for z in leiste if z.get("link_to") == "Ein- und Austritt")
		self.assertFalse(eintrag.get("hidden"))
		ziele = [i.link_to for i in frappe.get_doc("Sidebar", "Ein- und Austritt").items]
		self.assertEqual(ziele[:2], ["TC Zugangscheckliste", "TC Checklistenvorlage"])

	# --- Vorlagen in der Maske wählen ---

	def test_vorlagen_waehlen_und_punkte_uebernehmen(self):
		ma = mitarbeiter("wahl", add_days(today(), 40), profile=("TC SDR", "TC Vertrieb (AE)"))
		self.assertEqual(team.vorlagen_vorschlag(ma.name), ["Alle Mitarbeitenden", "SDR", "Vertrieb (AE)"])
		frappe.delete_doc("TC Zugangscheckliste", liste(ma.name, "Eintritt").name, ignore_permissions=True, force=True)
		# von Hand: nur die Vorlage SDR gewählt
		doc = frappe.get_doc(
			{"doctype": "TC Zugangscheckliste", "art": "Eintritt", "mitarbeiter": ma.name, "vorlagenwahl": [{"vorlage": "SDR"}]}
		).insert(ignore_permissions=True)
		self.assertTrue(hat(doc, "Lead-Listen"))
		self.assertFalse(hat(doc, "Arbeitsvertrag"), "nur gewählte Vorlagen")
		# Vorlage dazunehmen und übernehmen: fehlende Punkte kommen dazu, vorhandene bleiben
		doc.punkte[1].erledigt = 1
		doc.append("vorlagenwahl", {"vorlage": "Alle Mitarbeitenden"})
		doc.save(ignore_permissions=True)
		anzahl = len(doc.punkte)
		neu = doc.punkte_uebernehmen()
		self.assertGreater(neu, 10)
		self.assertEqual(len(doc.reload().punkte), anzahl + neu)
		self.assertTrue(hat(doc, "Arbeitsvertrag"))
		self.assertTrue(doc.punkte[1].erledigt, "Haken bleiben")
		self.assertEqual(doc.punkte_uebernehmen(), 0, "zweimal ohne Dubletten")

	def test_erhalten_und_entzogen(self):
		ma = mitarbeiter("erhalten", add_days(today(), -100))
		eintritt = liste(ma.name, "Eintritt")
		for p in eintritt.punkte:
			p.erledigt = int(p.aufgabe.startswith(("Laptop ausgeben", "Konto und Postfach in Microsoft 365", "Personalfragebogen")))
		eintritt.save(ignore_permissions=True)
		zeilen = team.erhalten(ma.name)
		self.assertEqual({z["aufgabe"][:6] for z in zeilen}, {"Laptop", "Konto "}, "nur Erhaltenes mit Rückgabe")
		self.assertFalse(any(z["entzogen"] for z in zeilen))
		ma.reload()
		ma.relieving_date = add_days(today(), 5)
		ma.save(ignore_permissions=True)
		austritt = liste(ma.name, "Austritt")
		punkt(austritt, "Laptop zurücknehmen").erledigt = 1
		austritt.save(ignore_permissions=True)
		stand = {z["aufgabe"][:6]: z["entzogen"] for z in team.erhalten(ma.name)}
		self.assertEqual(stand, {"Laptop": True, "Konto ": False})

	def test_beispiel_nur_einmal(self):
		from tc_backoffice.einrichtung import team as einrichtung_team

		einrichtung_team.beispiel()
		einrichtung_team.beispiel()
		ma = frappe.get_all("Employee", filters={"company_email": einrichtung_team.BEISPIEL_MAIL}, pluck="name")
		self.assertEqual(len(ma), 1)
		doc = liste(ma[0], "Eintritt")
		self.assertEqual(gewaehlt(doc), ["Alle Mitarbeitenden", "SDR", "Vertrieb (AE)"])
		self.assertTrue(punkt(doc, "Laptop ausgeben").erledigt)
