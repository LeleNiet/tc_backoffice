#!/usr/bin/env python3
"""Keine Konfliktmarker von git im Repository (PR 55 hatte sie auf die Startseite gebracht).

Prüft alle von git verfolgten Textdateien; Ausgang 1 bei einem Fund. Läuft in `make skript-test` und damit in CI.
"""

import pathlib
import re
import subprocess
import sys
import unittest

WURZEL = pathlib.Path(__file__).resolve().parent.parent
MARKER = re.compile(r"^(<{7}( |$)|={7}$|>{7}( |$))", re.M)


def funde(wurzel: pathlib.Path = WURZEL) -> list[str]:
	dateien = subprocess.run(["git", "ls-files", "-z"], cwd=wurzel, capture_output=True, check=True).stdout.split(b"\0")
	out = []
	for name in filter(None, dateien):
		pfad = wurzel / name.decode()
		try:
			text = pfad.read_text(encoding="utf-8")
		except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
			continue
		for m in MARKER.finditer(text):
			out.append(f"{name.decode()}:{text.count(chr(10), 0, m.start()) + 1}: {m.group(0)}")
	return out


class TestKonfliktmarker(unittest.TestCase):
	def test_muster(self):
		self.assertTrue(MARKER.search("a\n<<<<<<< HEAD\nb"))
		self.assertTrue(MARKER.search(">>>>>>> origin/main"))
		self.assertTrue(MARKER.search("x\n=======\ny"))
		self.assertFalse(MARKER.search("Überschrift\n========\n"))
		self.assertFalse(MARKER.search("a <<<<<<< b"))

	def test_repository_ohne_marker(self):
		self.assertEqual(funde(), [])


if __name__ == "__main__":
	unittest.main()
