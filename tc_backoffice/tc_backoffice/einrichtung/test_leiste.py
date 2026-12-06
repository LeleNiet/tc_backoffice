"""Leiste links und Namen in App Control: geordnet, ohne „TC“."""

import frappe
from frappe.boot import get_module_sidebars
from frappe.tests import IntegrationTestCase

from tc_backoffice.einrichtung import oberflaeche


class TestLeiste(IntegrationTestCase):
	def test_gruppen_in_der_leiste(self):
		frappe.set_user("Administrator")
		leiste = get_module_sidebars()["Traeger Complete"]
		gruppen = [i["label"] for i in leiste["items"] if i["type"] == "Section Break"]
		self.assertEqual(gruppen, ["Produkt", "Technik"])  # App Control nur Steuerung des Produkts (Nutzer 5.12.)
		self.assertFalse([i["label"] for i in leiste["items"] if i["label"].startswith("TC ")])

	def test_startseite_zeigt_leiste_von_app_control(self):
		"""Der Desk zeigt auf einem Workspace die erste Leiste, die ihn führt. Jede Leiste eines Moduls führt
		alle Workspaces des Moduls; deshalb liegt „Ein- und Austritt“ in einem eigenen Modul ohne Workspace."""
		from frappe.boot import get_module_sidebars

		fuehren = [name for name, leiste in get_module_sidebars().items() if "Traeger Complete" in (leiste.get("workspaces") or [])]
		self.assertEqual(fuehren, ["Traeger Complete"])

	def test_uebrige_seiten_im_erp_und_personalwesen(self):
		"""Was nicht zur Steuerung des Produkts gehört, steht im ERP oder im Personalwesen, nicht doppelt in App Control."""
		from frappe.desk.doctype.dock.dock import resolve_app_dock

		from tc_backoffice.einrichtung import navigation

		navigation.einrichten()
		leisten = get_module_sidebars()
		app_control = {i.get("link_to") for i in leisten["Traeger Complete"]["items"]}
		erp = {i.get("link_to") for n in ("Verträge und Abrechnung", "Bank und Belege") for i in leisten[n]["items"]}
		for ziel in ("TC Vertrag", "Subscription", "TC Rechnungslauf", "Dunning", "TC Beleg", "TC Lastschrift", "TC Lastschriftgebuehren", "TC Preisaenderung"):
			self.assertIn(ziel, erp)
			self.assertNotIn(ziel, app_control)
		self.assertIn("TC Lohnbericht", {i.get("link_to") for i in leisten["Ein- und Austritt"]["items"]})
		dock = {z["link_to"]: z.get("hidden") for z in resolve_app_dock("erpnext", upto="site", gated=False)}
		self.assertEqual(dock.get("Verträge und Abrechnung"), 0)
		self.assertEqual(dock.get("Bank und Belege"), 0)
		for name in ("Verträge und Abrechnung", "Bank und Belege", "Ein- und Austritt"):
			self.assertEqual(leisten[name].get("workspaces"), [], name)

	def test_module_von_app_control_nur_app_control(self):
		"""Das Menü „Module“ im Kopf der Leiste listet je App deren Leisten; eingehängte gehören zu ERP und Personalwesen."""
		boot = frappe._dict(module_sidebars=get_module_sidebars(), app_data=[])
		oberflaeche.kacheln(boot)
		eigene = sorted(n for n, l in boot.module_sidebars.items() if l.get("app") == "tc_backoffice")
		self.assertEqual(eigene, ["Traeger Complete"])
		self.assertEqual(boot.module_sidebars["Bank und Belege"]["app"], "erpnext")
		self.assertEqual(boot.module_sidebars["Verträge und Abrechnung"]["app"], "erpnext")
		self.assertEqual(boot.module_sidebars["Ein- und Austritt"]["app"], "hrms")
		# Im Menü „Module“ steht App Control mit Symbol (vorher leer, Meldung Nutzer 6.12.)
		self.assertEqual(boot.module_sidebars["Traeger Complete"].get("header_icon"), "sliders-horizontal")

	def test_helpdesk_kurz_und_deutsch(self):
		"""Helpdesk liefert keine Leiste; ohne eigene listete der Desk alle HD-Masken mit „HD“ davor (Nutzer 5.12.2026)."""
		if "helpdesk" not in frappe.get_installed_apps():
			self.skipTest("Helpdesk nicht installiert")
		from tc_backoffice.einrichtung import navigation

		navigation.leisten_einlesen()
		frappe.set_user("Administrator")
		leiste = get_module_sidebars()["Helpdesk"]
		self.assertFalse(leiste.get("computed"))
		links = [i for i in leiste["items"] if i["type"] == "Link"]
		self.assertLessEqual(len(links), 15)
		self.assertFalse([i["label"] for i in leiste["items"] if i["label"].startswith("HD ")])
		ziele = {i.get("link_to") for i in links}
		for ziel in ("Helpdesk", "HD Ticket", "HD Customer", "HD Agent", "HD Team", "HD Settings", "Ticket Analytics"):
			self.assertIn(ziel, ziele)
		self.assertNotIn("DocType", ziele)  # kein „12 weitere nicht angezeigt“
		self.assertIn("/helpdesk", {i.get("url") for i in links})
		self.assertEqual(leiste.get("app"), "helpdesk")  # gehört unter „Module“ zu Helpdesk, nicht zu App Control

	def test_kachel_oeffnet_app_control(self):
		"""Eine weitere Leiste im Modul (alte Datei „Ein- und Austritt“ auf dem Mac, 5.12.) darf den Workspace nicht führen,
		sonst landet der Klick auf die Kachel dort."""
		leisten = get_module_sidebars()
		fremd = {**leisten["Ein- und Austritt"], "module": "Traeger Complete", "workspaces": ["Traeger Complete"]}
		boot = frappe._dict(module_sidebars={"Ein- und Austritt": fremd, **leisten}, app_data=[])
		oberflaeche.kacheln(boot)
		fuehrend = [n for n, l in boot.module_sidebars.items() if "Traeger Complete" in (l.get("workspaces") or [])]
		self.assertEqual(fuehrend, ["Traeger Complete"])

	def test_doppelte_leiste_wird_nicht_eingelesen(self):
		from tc_backoffice.einrichtung import navigation

		docs = {"a.json": {"doctype": "Sidebar", "name": "X"}, "b.json": {"doctype": "Sidebar", "name": "X"}, "c.json": {"doctype": "Sidebar", "name": "Y"}}
		self.assertEqual(navigation._doppelte(list(docs), docs.get), ["a.json", "b.json"])

	def test_namen_ohne_tc(self):
		oberflaeche.einrichten()
		frappe.local.lang = "de"
		self.assertEqual(frappe._("TC Beleg"), "Belege")
		self.assertEqual(frappe._("TC Schnittstellenprotokoll"), "Schnittstellenprotokoll")


class TestStartseite(IntegrationTestCase):
	def test_kennzahlen_und_uebersicht(self):
		oberflaeche.startseite()
		ws = frappe.get_doc("Workspace", "Traeger Complete")
		self.assertFalse(ws.number_cards)  # keine Kennzahlen oben (Wunsch Nutzer)
		block = frappe.get_doc("Custom HTML Block", oberflaeche.STARTSEITE)
		self.assertFalse(block.private)
		for gruppe in ("Produkt", "Technik"):
			self.assertIn(f"<h2>{gruppe}</h2>", block.html)
		self.assertIn('href="/app/tc-pakete"', block.html)
		# Wiederholbar: zweiter Lauf ändert nichts
		vorher = block.modified
		oberflaeche.startseite()
		self.assertEqual(frappe.db.get_value("Custom HTML Block", oberflaeche.STARTSEITE, "modified"), vorher)
