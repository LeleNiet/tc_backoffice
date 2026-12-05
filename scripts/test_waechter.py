"""Tests für scripts/waechter.py. Aufruf: python3 scripts/test_waechter.py"""
import json
import pathlib
import shutil
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import waechter  # noqa: E402


class Gerüst(unittest.TestCase):
	"""Kleines Repository mit apps.json, hooks.py und einer Python-Datei."""

	def setUp(self):
		self.wurzel = pathlib.Path(tempfile.mkdtemp())
		self.addCleanup(shutil.rmtree, self.wurzel)
		(self.wurzel / "deploy").mkdir()
		(self.wurzel / "deploy" / "apps.json").write_text(
			json.dumps([{"name": "frappe"}, {"name": "erpnext"}, {"name": "payments"}]), encoding="utf-8"
		)
		self.paket = self.wurzel / "tc_backoffice" / "tc_backoffice"
		self.paket.mkdir(parents=True)
		self.hooks('app_name = "tc_backoffice"\ndoc_events = {"Customer": {"validate": "x.y"}}\n')

	def hooks(self, text):
		(self.paket / "hooks.py").write_text(text, encoding="utf-8")

	def py(self, text, name="modul.py"):
		(self.paket / name).write_text(textwrap.dedent(text), encoding="utf-8")


class TestWaechter(Gerüst):
	def test_sauber(self):
		self.py(
			"""
			import frappe
			from erpnext.accounts.utils import get_fiscal_year
			frappe.flags.in_test = True
			frappe.local.lang = "de"
			x = get_fiscal_year
			class Eigenes:
				pass
			Eigenes.feld = 1
			"""
		)
		self.assertEqual(waechter.pruefen(self.wurzel), [])

	def test_override_doctype_class(self):
		self.hooks('override_doctype_class = {"Sales Invoice": "tc_backoffice.x.Rechnung"}\n')
		self.assertIn("override_doctype_class", " ".join(waechter.pruefen(self.wurzel)))

	def test_override_whitelisted_methods(self):
		self.hooks('override_whitelisted_methods = {"frappe.client.get": "tc_backoffice.x.get"}\n')
		self.assertTrue(waechter.pruefen(self.wurzel))

	def test_monkey_patch_modul(self):
		self.py("import erpnext.controllers.taxes_and_totals as t\nt.calculate = lambda self: None\n")
		self.assertIn("überschreibt", " ".join(waechter.pruefen(self.wurzel)))

	def test_monkey_patch_klasse(self):
		self.py("from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice\nSalesInvoice.validate = None\n")
		self.assertTrue(waechter.pruefen(self.wurzel))

	def test_monkey_patch_frappe(self):
		self.py("import frappe\nfrappe.sendmail = print\n")
		self.assertTrue(waechter.pruefen(self.wurzel))

	def test_setattr(self):
		self.py("import frappe.utils\nsetattr(frappe.utils, 'now', None)\n")
		self.assertIn("setattr", " ".join(waechter.pruefen(self.wurzel)))

	def test_fixture_doctype(self):
		self.hooks('fixtures = ["Custom Field", {"dt": "DocType", "filters": []}]\n')
		self.assertIn("fixtures", " ".join(waechter.pruefen(self.wurzel)))

	def test_fixture_datei_mit_doctype(self):
		(self.paket / "fixtures").mkdir()
		(self.paket / "fixtures" / "doctype.json").write_text(
			json.dumps([{"doctype": "DocType", "name": "Sales Invoice"}]), encoding="utf-8"
		)
		self.assertTrue(waechter.pruefen(self.wurzel))

	def test_unterpaket_mit_fremdem_namen(self):
		(self.paket / "erpnext").mkdir()
		self.assertIn("fremden App", " ".join(waechter.pruefen(self.wurzel)))

	def test_bau_aendert_fremde_quellen(self):
		(self.wurzel / "deploy" / "Containerfile").write_text(
			"FROM x\nRUN sed -i 's/a/b/' apps/erpnext/erpnext/hooks.py\n", encoding="utf-8"
		)
		self.assertIn("Bau", " ".join(waechter.pruefen(self.wurzel)))

	def test_echtes_repository_ist_sauber(self):
		self.assertEqual(waechter.pruefen(), [])


if __name__ == "__main__":
	unittest.main()
