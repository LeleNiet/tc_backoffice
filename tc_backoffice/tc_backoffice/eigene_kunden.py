"""Vertrieb liest Rechnungen, Zahlungen und Mahnungen nur seiner eigenen Kunden (Plan, Rollen in Frappe).

„Eigener Kunde“ heißt: Der Kunde hat die Person als Kundenbetreuer (Feld account_manager). Bei
„Gewonnen“ trägt die eigene App den Besitzer des Deals dort ein. Wer zusätzlich eine Rolle mit
breiterer Sicht hat (Buchhaltung, Geschäftsführung, Support, Technik, Steuerberater), sieht alles.
Nur über die Hooks permission_query_conditions und has_permission; Frappe-Rechte bleiben unberührt.
"""

import frappe

BEGRENZT = "TC Vertrieb"
BREIT = {
	"Administrator",
	"System Manager",
	"TC Technik",
	"TC Buchhaltung",
	"TC Geschäftsführung",
	"TC Onboarding Support",
	"TC Steuerberater",
	"Accounts User",
	"Accounts Manager",
}
# DocType -> (Feld des Kunden, Bedingung für die Art der Partei)
FELD = {
	"Sales Invoice": ("customer", None),
	"Dunning": ("customer", None),
	"Payment Entry": ("party", ("party_type", "Customer")),
}


def begrenzt(user: str | None = None) -> bool:
	user = user or frappe.session.user
	rollen = set(frappe.get_roles(user))
	return BEGRENZT in rollen and not (rollen & BREIT)


def _eigene(user: str) -> list[str]:
	return frappe.get_all("Customer", filters={"account_manager": user}, pluck="name")


def bedingung(doctype: str, user: str | None = None) -> str:
	user = user or frappe.session.user
	if not begrenzt(user):
		return ""
	feld, partei = FELD[doctype]
	teile = [f"`tab{doctype}`.`{feld}` in (select `name` from `tabCustomer` where `account_manager` = {frappe.db.escape(user)})"]
	if partei:
		teile.append(f"`tab{doctype}`.`{partei[0]}` = {frappe.db.escape(partei[1])}")
	return "(" + " and ".join(teile) + ")"


def rechnung_bedingung(user=None, doctype=None):
	return bedingung("Sales Invoice", user)


def zahlung_bedingung(user=None, doctype=None):
	return bedingung("Payment Entry", user)


def mahnung_bedingung(user=None, doctype=None):
	return bedingung("Dunning", user)


def darf(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if not begrenzt(user):
		return True
	feld, partei = FELD[doc.doctype]
	if partei and doc.get(partei[0]) != partei[1]:
		return False
	kunde = doc.get(feld)
	return bool(kunde) and frappe.db.get_value("Customer", kunde, "account_manager") == user
