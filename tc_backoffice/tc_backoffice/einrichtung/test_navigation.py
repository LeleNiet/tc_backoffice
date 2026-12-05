import frappe
from frappe.desk.doctype.dock.dock import get_dock, get_site_dock, resolve_app_dock, save_site_dock
from frappe.tests import IntegrationTestCase

from tc_backoffice.einrichtung import navigation

# Was die Leiste von ERPNext und HR für alle zeigen muss (Plan, Apps und Module)
SICHTBAR = {
	"erpnext": ["Setup", "Accounts", "Selling", "Projects", "Assets"],
	"hrms": ["HR Setup", "Leaves", "Expenses", "Tenure"],
}


def leiste(app: str) -> dict[str, int]:
	return {e["link_to"]: e["hidden"] for e in resolve_app_dock(app, gated=False) if e["link_type"] == "Sidebar"}


class TestNavigation(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		navigation.einrichten()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_nicht_benoetigte_bereiche_ausgeblendet(self):
		for app, eintraege in navigation.AUSGEBLENDET.items():
			stand = leiste(app)
			for eintrag in eintraege:
				self.assertEqual(stand.get(eintrag), 1, f"{app}: {eintrag} sichtbar")

	def test_benoetigte_bereiche_sichtbar(self):
		for app, eintraege in SICHTBAR.items():
			stand = leiste(app)
			for eintrag in eintraege:
				self.assertEqual(stand.get(eintrag), 0, f"{app}: {eintrag} fehlt oder ausgeblendet")

	def test_gilt_auch_fuer_andere_nutzer(self):
		frappe.set_user("Guest")
		stand = {e["link_to"]: e["hidden"] for e in resolve_app_dock("erpnext", gated=False)}
		self.assertEqual(stand.get("Stock"), 1)
		self.assertEqual(stand.get("Manufacturing"), 1)

	def test_wiederholbar_ohne_neue_fassung(self):
		vorher = frappe.db.get_value("Dock", get_dock("erpnext").name, "modified")
		navigation.einrichten()
		self.assertEqual(frappe.db.get_value("Dock", get_dock("erpnext").name, "modified"), vorher)

	def test_nach_aktualisierung_wieder_ausgeblendet(self):
		# Jemand blendet „Stock“ im Desk für alle ein; der Lauf nach migrate stellt den Plan wieder her.
		zeilen = [{**z, "hidden": 0 if z["link_to"] == "Stock" else z["hidden"]} for z in get_site_dock("erpnext")]
		save_site_dock("erpnext", zeilen)
		self.assertEqual(leiste("erpnext")["Stock"], 0)
		for hook in frappe.get_hooks("after_migrate", app_name="tc_backoffice"):
			frappe.get_attr(hook)()
		self.assertEqual(leiste("erpnext")["Stock"], 1)

	def test_eigene_anordnung_der_site_bleibt(self):
		# Ein zusätzlich ausgeblendeter Bereich und die Reihenfolge bleiben nach dem Lauf erhalten.
		zeilen = get_site_dock("erpnext")
		zeilen = [z for z in zeilen if z["link_to"] == "Selling"] + [z for z in zeilen if z["link_to"] != "Selling"]
		zeilen = [{**z, "hidden": 1 if z["link_to"] == "Assets" else z["hidden"]} for z in zeilen]
		save_site_dock("erpnext", zeilen)
		try:
			navigation.einrichten()
			self.assertEqual(leiste("erpnext")["Assets"], 1)
			self.assertEqual(resolve_app_dock("erpnext", gated=False)[0]["link_to"], "Selling")
		finally:
			frappe.delete_doc("Dock", get_dock("erpnext").name, ignore_permissions=True, force=True)
			frappe.clear_cache()
			navigation.einrichten()
			frappe.db.commit()

	def test_fehlender_eintrag_kommt_sichtbar_dazu(self):
		# Eine Anordnung, die einen Eintrag der App nicht nennt (z. B. neu nach einer Aktualisierung)
		zeilen = [z for z in get_site_dock("erpnext") if z["link_to"] != "Projects"]
		save_site_dock("erpnext", zeilen)
		self.assertNotIn("Projects", leiste("erpnext"))
		navigation.einrichten()
		self.assertEqual(leiste("erpnext")["Projects"], 0)


class TestLeistenEinlesen(IntegrationTestCase):
	"""Bestehende Site wie auf dem Mac (5.12.2026): Die Leiste von App Control fehlte in der Datenbank oder war veraltet
	und trug einen jüngeren Zeitstempel als die Datei, deshalb las `bench migrate` sie nicht ein."""

	def tearDown(self):
		navigation.einrichten()  # liest die Leisten ein und hängt sie wieder in die Leiste von ERPNext

	def ziele(self):
		return [i.link_to for i in frappe.get_doc("Sidebar", "Traeger Complete").items]

	def test_zweiter_lauf_aendert_nichts(self):
		navigation.leisten_einlesen()
		self.assertEqual(navigation.leisten_einlesen(), [])

	def test_veraltete_leiste_mit_juengerem_zeitstempel(self):
		navigation.leisten_einlesen()
		soll = self.ziele()
		zeile = frappe.get_doc("Sidebar", "Traeger Complete").items[2]
		frappe.db.set_value(zeile.doctype, zeile.name, {"label": "Träger", "link_type": "Page", "link_to": "tc-traeger"}, update_modified=False)
		frappe.db.set_value("Sidebar", "Traeger Complete", "modified", "2030-01-01 00:00:00", update_modified=False)
		self.assertNotEqual(self.ziele(), soll)
		self.assertIn("Sidebar Traeger Complete", navigation.leisten_einlesen())
		self.assertEqual(self.ziele(), soll)

	def test_fehlende_leiste(self):
		navigation.leisten_einlesen()
		soll = self.ziele()
		frappe.delete_doc("Sidebar", "Traeger Complete", force=True, ignore_permissions=True)
		self.assertFalse(frappe.db.exists("Sidebar", "Traeger Complete"))
		self.assertIn("Sidebar Traeger Complete", navigation.leisten_einlesen())
		self.assertEqual(self.ziele(), soll)
		self.assertNotIn("tc-traeger", soll)

	def test_alle_eigenen_dateien(self):
		namen = {p.split("/")[-1] for p in navigation._eigene_dateien()}
		self.assertTrue({"traeger_complete.json", "vertraege_und_abrechnung.json", "bank_und_belege.json", "ein-_und_austritt.json", "helpdesk.json"} <= namen)
		self.assertEqual(len(navigation._eigene_dateien()), 6)
