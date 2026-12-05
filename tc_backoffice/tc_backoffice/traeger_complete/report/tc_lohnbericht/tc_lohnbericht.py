"""Lohnbericht je Monat: Stunden, Urlaub und Krankheitstage je Person (lohnbericht.py)."""

from decimal import Decimal

from tc_backoffice import lohnbericht


def execute(filters=None):
	monat = (filters or {}).get("monat") or lohnbericht.vormonat()
	daten = [{k: float(v) if isinstance(v, Decimal) else v for k, v in z.items()} for z in lohnbericht.zeilen(monat)]
	return lohnbericht.spalten(), daten
