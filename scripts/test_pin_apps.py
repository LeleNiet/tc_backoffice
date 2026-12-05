"""Tests für scripts/pin_apps.py. Aufruf: python3 scripts/test_pin_apps.py"""
import json
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pin_apps  # noqa: E402

SHA_A = "a" * 40
SHA_B = "b" * 40


def app(name, **extra):
    eintrag = {"name": name, "url": f"https://github.com/beispiel/{name}", "branch": "version-16", "commit": SHA_A}
    eintrag.update(extra)
    return eintrag


class TestForm(unittest.TestCase):
    def test_gueltige_liste(self):
        self.assertEqual(pin_apps.fehler([app("frappe"), app("erpnext"), app("crm")]), [])

    def test_echte_liste_ist_gueltig(self):
        self.assertEqual(pin_apps.fehler(json.loads(pin_apps.APPS.read_text(encoding="utf-8"))), [])

    def test_reihenfolge(self):
        self.assertTrue(pin_apps.fehler([app("erpnext"), app("frappe")]))

    def test_doppelter_name(self):
        self.assertTrue(pin_apps.fehler([app("frappe"), app("erpnext"), app("crm"), app("crm")]))

    def test_kurzer_commit(self):
        self.assertTrue(pin_apps.fehler([app("frappe"), app("erpnext", commit="abc123")]))

    def test_name_mit_sonderzeichen(self):
        self.assertTrue(pin_apps.fehler([app("frappe"), app("erpnext"), app("x; rm")]))

    def test_fremde_quelle(self):
        self.assertTrue(pin_apps.fehler([app("frappe"), app("erpnext", url="https://example.org/erpnext")]))


class TestHead(unittest.TestCase):
    def test_nimmt_nur_den_genauen_zweig(self):
        ausgabe = f"{SHA_B}\trefs/heads/a/main\n{SHA_A}\trefs/heads/main\n"
        with mock.patch.object(pin_apps.subprocess, "run") as run:
            run.return_value.stdout = ausgabe
            self.assertEqual(pin_apps.head("https://github.com/x/y", "main"), SHA_A)
            self.assertEqual(run.call_args.args[0][-1], "refs/heads/main")

    def test_fehlender_zweig(self):
        with mock.patch.object(pin_apps.subprocess, "run") as run:
            run.return_value.stdout = f"{SHA_B}\trefs/heads/a/main\n"
            with self.assertRaises(SystemExit):
                pin_apps.head("https://github.com/x/y", "main")


if __name__ == "__main__":
    unittest.main()
