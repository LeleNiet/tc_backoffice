"""Neues Feld „Name des Trägers“ am Mandantenstatus: der nächste Abgleich liest einmal alle Träger neu."""

import frappe

from tc_backoffice.abgleich import ZEIGER


def execute():
	frappe.db.set_default(ZEIGER, None)
