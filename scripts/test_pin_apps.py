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


class TestBasis(unittest.TestCase):
    TEXT = "ARG X=1\nARG BASIS_IMAGE=frappe/erpnext:v16.61.0@sha256:" + "1" * 64 + "\nARG Y=2\n"
    TAGS = [
        {"name": "v16.9.0", "digest": "sha256:" + "9" * 64},
        {"name": "v16.62.0", "digest": "sha256:" + "6" * 64},
        {"name": "v16.62.0-rc", "digest": "sha256:" + "7" * 64},
        {"name": "v17.0.0", "digest": "sha256:" + "8" * 64},
        {"name": "version-16", "digest": "sha256:" + "5" * 64},
    ]

    def test_lesen(self):
        self.assertEqual(pin_apps.basis_lesen(self.TEXT), ("v16.61.0", "sha256:" + "1" * 64))

    def test_echtes_containerfile(self):
        tag, _digest = pin_apps.basis_lesen(pin_apps.CONTAINERFILE.read_text(encoding="utf-8"))
        self.assertTrue(tag.startswith("v16."))

    def test_setzen_aendert_nur_die_zeile(self):
        neu = pin_apps.basis_setzen(self.TEXT, "v16.62.0", "sha256:" + "6" * 64)
        self.assertEqual(pin_apps.basis_lesen(neu), ("v16.62.0", "sha256:" + "6" * 64))
        self.assertTrue(neu.startswith("ARG X=1\n") and neu.endswith("ARG Y=2\n"))

    def test_setzen_lehnt_ungueltiges_ab(self):
        with self.assertRaises(SystemExit):
            pin_apps.basis_setzen(self.TEXT, "latest", "sha256:" + "6" * 64)

    def test_neuester_tag_bleibt_in_der_hauptversion(self):
        # numerisch statt alphabetisch, keine Vorabversionen, nie v17 (Hauptversion nur von Hand)
        self.assertEqual(pin_apps.neuester_tag(self.TAGS), ("v16.62.0", "sha256:" + "6" * 64))

    def test_gewuenschter_tag(self):
        self.assertEqual(pin_apps.neuester_tag(self.TAGS, "v16.9.0")[0], "v16.9.0")
        with self.assertRaises(SystemExit):
            pin_apps.neuester_tag(self.TAGS, "v16.1.0")


class TestZweige(unittest.TestCase):
    def test_feste_apps_bleiben(self):
        apps = [app("frappe", fest=True), app("crm"), app("raven", fest=True)]
        with mock.patch.object(pin_apps, "head", return_value=SHA_B):
            aenderungen = pin_apps.zweige_anheben(apps)
        self.assertEqual([a["name"] for a in aenderungen], ["crm"])
        self.assertEqual([a["commit"] for a in apps], [SHA_A, SHA_B, SHA_A])

    def test_feste_apps_nur_melden(self):
        apps = [app("frappe", fest=True), app("crm"), app("raven", fest=True, branch="main")]
        with mock.patch.object(pin_apps, "head", return_value=SHA_B):
            neu = pin_apps.feste_pruefen(apps)
        self.assertEqual(neu, [{"name": "raven", "alt": SHA_A, "neu": SHA_B}])
        self.assertEqual([a["commit"] for a in apps], [SHA_A, SHA_A, SHA_A])

    def test_feste_apps_auf_stand(self):
        with mock.patch.object(pin_apps, "head", return_value=SHA_A):
            self.assertEqual(pin_apps.feste_pruefen([app("insights", fest=True, branch="main")]), [])


if __name__ == "__main__":
    unittest.main()
