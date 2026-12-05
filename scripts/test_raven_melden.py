"""Tests für scripts/raven_melden.py. Aufruf: python3 scripts/test_raven_melden.py"""
import io
import json
import pathlib
import sys
import unittest
import urllib.error
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import raven_melden  # noqa: E402

UMGEBUNG = {"TC_RAVEN_URL": "https://test-office.example", "TC_RAVEN_TOKEN": "k:g", "TC_RAVEN_KANAL": "betrieb"}


class TestRaven(unittest.TestCase):
	def leise(self, *args, **kwargs):
		with redirect_stdout(io.StringIO()) as ausgabe:
			ergebnis = raven_melden.melden(*args, **kwargs)
		return ergebnis, ausgabe.getvalue()

	def test_ohne_einrichtung_nur_protokoll(self):
		oeffnen = mock.Mock()
		ergebnis, ausgabe = self.leise("x", umgebung={}, oeffnen=oeffnen)
		self.assertFalse(ergebnis)
		oeffnen.assert_not_called()
		self.assertIn("nur Protokoll", ausgabe)

	def test_anfrage(self):
		oeffnen = mock.MagicMock()
		oeffnen.return_value.__enter__.return_value.status = 200
		ergebnis, _ = self.leise("ERPNext rot", umgebung=UMGEBUNG, oeffnen=oeffnen)
		self.assertTrue(ergebnis)
		anfrage = oeffnen.call_args.args[0]
		self.assertEqual(anfrage.full_url, "https://test-office.example/api/resource/Raven%20Message")
		self.assertEqual(anfrage.get_header("Authorization"), "token k:g")
		self.assertEqual(json.loads(anfrage.data)["channel_id"], "betrieb")

	def test_nur_https(self):
		oeffnen = mock.Mock()
		ergebnis, _ = self.leise("x", umgebung={**UMGEBUNG, "TC_RAVEN_URL": "http://office.example"}, oeffnen=oeffnen)
		self.assertFalse(ergebnis)
		oeffnen.assert_not_called()

	def test_fehler_bricht_nicht_ab_und_zeigt_kein_token(self):
		oeffnen = mock.Mock(side_effect=urllib.error.URLError("k:g abgelehnt"))
		ergebnis, ausgabe = self.leise("x", umgebung=UMGEBUNG, oeffnen=oeffnen)
		self.assertFalse(ergebnis)
		self.assertNotIn("k:g", ausgabe)


if __name__ == "__main__":
	unittest.main()
