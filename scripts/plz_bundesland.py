#!/usr/bin/env python3
"""Erzeugt die Zuordnung Postleitzahl → Bundesland für `tc_backoffice/bundesland.py`.

Quelle: Postleitzahlen von GeoNames (https://www.geonames.org, Datei `DE.txt` aus `export/zip/DE.zip`),
Lizenz Creative Commons Namensnennung 4.0. Die Datei ist tabulatorgetrennt: Land, PLZ, Ort, Bundesland, Kürzel, …

Aufruf: python3 scripts/plz_bundesland.py <DE.txt> [Stand JJJJ-MM-TT]
Schreibt `tc_backoffice/tc_backoffice/plz_bundesland.json`.
"""

import collections
import csv
import json
import sys
from pathlib import Path

ZIEL = Path(__file__).resolve().parent.parent / "tc_backoffice" / "tc_backoffice" / "plz_bundesland.json"
LAENDER = {
	"BW": "Baden-Württemberg",
	"BY": "Bayern",
	"BE": "Berlin",
	"BB": "Brandenburg",
	"HB": "Bremen",
	"HH": "Hamburg",
	"HE": "Hessen",
	"MV": "Mecklenburg-Vorpommern",
	"NI": "Niedersachsen",
	"NW": "Nordrhein-Westfalen",
	"RP": "Rheinland-Pfalz",
	"SL": "Saarland",
	"SN": "Sachsen",
	"ST": "Sachsen-Anhalt",
	"SH": "Schleswig-Holstein",
	"TH": "Thüringen",
}
KUERZEL = {name: kurz for kurz, name in LAENDER.items()}
# Die Quelle führt Stadtteile der Stadtstaaten an der Landesgrenze teils unter dem Nachbarland
# (zum Beispiel „Hamburg Bergedorf“ unter Schleswig-Holstein). Der Ortsname entscheidet, begrenzt auf die Leitbereiche.
STADTSTAATEN = (("Hamburg", "HH", ("20", "21", "22")), ("Berlin", "BE", ("10", "12", "13", "14")), ("Bremen", "HB", ("27", "28")))


def land_der_zeile(plz: str, ort: str, land: str) -> str | None:
	for stadt, kurz, bereiche in STADTSTAATEN:
		if plz.startswith(bereiche) and (ort == stadt or ort.startswith(stadt + " ")):
			return kurz
	return KUERZEL.get(land)


def einlesen(zeilen) -> dict:
	"""PLZ → {Ort → Kürzel}. Zeilen ohne Bundesland (Jungholz, österreichisches Gebiet) entfallen."""
	orte = collections.defaultdict(dict)
	for zeile in csv.reader(zeilen, delimiter="\t", quoting=csv.QUOTE_NONE):
		if len(zeile) < 4 or zeile[0] != "DE":
			continue
		plz, ort = zeile[1].strip(), zeile[2].strip()
		kurz = land_der_zeile(plz, ort, zeile[3].strip())
		if kurz and len(plz) == 5 and plz.isdigit():
			orte[plz][ort] = kurz
	return orte


def zuordnung(orte: dict, stand: str) -> dict:
	eindeutig = collections.defaultdict(list)
	mehrdeutig = {}
	for plz in sorted(orte):
		laender = collections.Counter(orte[plz].values())
		if len(laender) == 1:
			eindeutig[next(iter(laender))].append(plz)
			continue
		(erstes, n1), (_zweites, n2) = laender.most_common(2)
		mehrdeutig[plz] = {"meist": erstes if n1 > n2 else "", "orte": dict(sorted(orte[plz].items()))}
	return {
		"quelle": "GeoNames (https://www.geonames.org), Postleitzahlen Deutschland",
		"lizenz": "Creative Commons Namensnennung 4.0 (CC BY 4.0)",
		"stand": stand,
		"laender": LAENDER,
		"plz": {kurz: " ".join(eindeutig[kurz]) for kurz in LAENDER},
		"mehrdeutig": mehrdeutig,
	}


def main(argv: list[str]) -> int:
	if len(argv) < 2:
		print(__doc__)
		return 2
	with open(argv[1], encoding="utf-8", newline="") as datei:
		daten = zuordnung(einlesen(datei), argv[2] if len(argv) > 2 else "")
	ZIEL.write_text(json.dumps(daten, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
	anzahl = sum(len(v.split()) for v in daten["plz"].values())
	print(f"{anzahl} eindeutige und {len(daten['mehrdeutig'])} mehrdeutige Postleitzahlen → {ZIEL}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv))
