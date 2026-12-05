#!/usr/bin/env python3
"""Test der Erzeugung der Zuordnung Postleitzahl → Bundesland (ohne Docker)."""

import unittest

import plz_bundesland as erzeugung

ZEILEN = [
	"DE\t80331\tMünchen\tBayern\tBY\t\t\t\t\t48.1\t11.5\t4",
	"DE\t21039\tHamburg\tHamburg\tHH",
	"DE\t21039\tHamburg Bergedorf\tSchleswig-Holstein\tSH",
	"DE\t21039\tBörnsen\tSchleswig-Holstein\tSH",
	"DE\t22113\tHamburg Billstedt\tSchleswig-Holstein\tSH",
	"DE\t12529\tBerlin\tBerlin\tBE",
	"DE\t12529\tSchönefeld\tBrandenburg\tBB",
	"DE\t23823\tBerlin\tSchleswig-Holstein\tSH",
	"DE\t87491\tJungholz\t\t",
	"AT\t1010\tWien\tWien\t09",
]


class TestErzeugung(unittest.TestCase):
	def setUp(self):
		self.daten = erzeugung.zuordnung(erzeugung.einlesen(ZEILEN), "2026-12-06")

	def test_eindeutige_postleitzahlen(self):
		self.assertEqual(self.daten["plz"]["BY"], "80331")
		self.assertEqual(self.daten["plz"]["HH"], "22113")  # Stadtteil von Hamburg, in der Quelle beim Nachbarland
		self.assertEqual(self.daten["plz"]["SH"], "23823")  # das Dorf Berlin in Schleswig-Holstein bleibt dort
		self.assertEqual(len(self.daten["laender"]), 16)

	def test_ueber_die_landesgrenze(self):
		grenze = self.daten["mehrdeutig"]
		self.assertEqual(set(grenze), {"21039", "12529"})
		self.assertEqual(grenze["21039"], {"meist": "HH", "orte": {"Börnsen": "SH", "Hamburg": "HH", "Hamburg Bergedorf": "HH"}})
		self.assertEqual(grenze["12529"]["meist"], "")  # Gleichstand bleibt offen

	def test_ohne_bundesland_und_ausland_entfallen(self):
		alle = " ".join(self.daten["plz"].values()).split() + list(self.daten["mehrdeutig"])
		self.assertNotIn("87491", alle)
		self.assertNotIn("1010", alle)


if __name__ == "__main__":
	unittest.main()
