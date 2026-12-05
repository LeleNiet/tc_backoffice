"""Wächter in der Site (BO-21): tc_backoffice überdeckt keine Datei und keinen DocType einer fremden App.

Ergänzt scripts/waechter.py um alles, was nur mit den installierten Apps prüfbar ist.
"""

import os

import frappe
from frappe.tests import IntegrationTestCase

APP = "tc_backoffice"
# Ordner, deren Dateien Frappe über alle Apps hinweg nach Pfad sucht: Gleiche Pfade überdecken sich.
GETEILTE_ORDNER = ("www", "templates")


def _dateien(app, ordner):
	wurzel = frappe.get_app_path(app, ordner)
	if not os.path.isdir(wurzel):
		return set()
	return {
		os.path.relpath(os.path.join(pfad, datei), wurzel)
		for pfad, _ordner, dateien in os.walk(wurzel)
		for datei in dateien
		if not datei.endswith((".pyc", "__init__.py"))
	}


class TestAktualisierbarkeit(IntegrationTestCase):
	def test_keine_ersetzenden_hooks(self):
		for hook in ("override_doctype_class", "override_whitelisted_methods", "override_doctype_dashboards"):
			self.assertFalse(frappe.get_hooks(hook, app_name=APP), hook)

	def test_keine_datei_einer_fremden_app_ueberdeckt(self):
		fremde = [a for a in frappe.get_installed_apps() if a != APP]
		for ordner in GETEILTE_ORDNER:
			eigene = _dateien(APP, ordner)
			for app in fremde:
				self.assertFalse(eigene & _dateien(app, ordner), f"{ordner} überdeckt Dateien von {app}")

	def test_eigene_doctypes_nur_in_eigenen_modulen(self):
		eigene_module = set(frappe.get_module_list(APP))
		for name, modul, custom in frappe.get_all("DocType", fields=["name", "module", "custom"], as_list=True):
			if modul in eigene_module:
				self.assertFalse(custom, f"{name}: eigener DocType als Custom DocType")
		# Kein DocType einer fremden App wurde in ein eigenes Modul verschoben.
		for app in frappe.get_installed_apps():
			if app == APP:
				continue
			for modul in frappe.get_module_list(app):
				pfad = frappe.get_module_path(modul)
				if not os.path.isdir(os.path.join(pfad, "doctype")):
					continue
				for ordner in os.listdir(os.path.join(pfad, "doctype")):
					name = frappe.db.get_value("DocType", {"name": ordner.replace("_", " ")}, "module")
					if name:
						self.assertNotIn(name, eigene_module, f"{ordner} gehört {app}")
