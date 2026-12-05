"""Freigabe „Gutschrift ab Schwelle“ (Plan, Rollen: Geschäftsführung).

Eine Rechnungskorrektur ab dem Betrag aus den Einstellungen bucht nur die Geschäftsführung. Im Monatslauf
wird sie zur Ausnahme und wartet auf die Freigabe (rechnungslauf.regel_gutschrift).
"""

import frappe
from frappe import _
from frappe.utils import flt

FREIGEBER = "TC Geschäftsführung"


def schwelle() -> float:
	"""Nettobetrag, ab dem die Freigabe nötig ist; 0 heißt: keine Schwelle."""
	return flt(frappe.db.get_single_value("TC Einstellungen", "gutschrift_freigabe_ab"), 2)


def braucht_freigabe(doc) -> bool:
	grenze = schwelle()
	return bool(doc.get("is_return")) and grenze > 0 and abs(flt(doc.get("net_total"), 2)) >= grenze


def vor_buchung(doc, method=None):
	"""Sales Invoice before_submit. Der Monatslauf bucht als System, nachdem er selbst geprüft hat."""
	if doc.flags.ignore_permissions or not braucht_freigabe(doc):
		return
	if FREIGEBER not in frappe.get_roles():
		frappe.throw(
			_("Eine Rechnungskorrektur ab {0} € netto bucht nur die Geschäftsführung.").format(frappe.format(schwelle(), "Float")),
			frappe.PermissionError,
			title=_("Freigabe"),
		)
