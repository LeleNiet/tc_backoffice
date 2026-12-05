"""BO-04: Rollen, Rollenprofile und Rechte nach dem Plan (Rollen und Rechte).

Grundsatz: gesperrt ist alles, was nicht ausdrücklich erlaubt ist. Jede Person kann mehrere
Rollenprofile haben (z. B. SDR und Vertrieb); Rechte addieren sich. Deshalb tragen die
Standardrollen der Apps nur, was alle ihre Träger dürfen; was eine Rolle zusätzlich darf,
hängt an einer eigenen Rolle „TC …“.

Rechte werden als Custom DocPerm gesetzt (Anpassung, kein Eingriff in fremden Code). Frappe
übernimmt beim ersten Eingriff in einen DocType dessen Standardrechte als Custom DocPerm.
"""

import frappe
from frappe.permissions import setup_custom_perms

RECHTE_ARTEN = ("read", "write", "create", "submit", "cancel", "amend", "delete", "export", "report", "print", "email", "share")

# Eigene Rollen (desk_access für alle)
ROLLEN = [
	"TC Technik",
	"TC Onboarding Support",
	"TC Buchhaltung",
	"TC Vertrieb",
	"TC SDR",
	"TC Geschäftsführung",
	"TC HR",
	"TC Mitarbeitende",
	"TC Steuerberater",
	"TC Dienstkonto",
]

# Rollenprofil -> Rollen. Standardrollen der Apps nur, wo deren Oberfläche sie verlangt
# (Frappe CRM: Sales User, Helpdesk: Agent).
# Insights, Learning und HR-Freigaben: Standardrollen der Apps (Plan, Apps und Module „Rollen“).
PROFILE = {
	"TC Technik und Betrieb": ["TC Technik", "System Manager", "Insights Admin", "Raven Admin"],
	"TC Onboarding und Support": ["TC Onboarding Support", "Sales User", "Projects User", "Agent", "Course Creator", "Moderator"],
	"TC Buchhaltung": ["TC Buchhaltung", "Accounts User", "Insights User"],
	"TC Vertrieb (AE)": ["TC Vertrieb", "Sales User"],
	"TC SDR": ["TC SDR", "Sales User"],
	"TC Geschäftsführung": [
		"TC Geschäftsführung", "Sales Manager", "Accounts Manager", "Projects Manager", "Insights User",
		"Leave Approver", "Expense Approver",
	],
	"TC HR": ["TC HR", "HR User", "HR Manager", "Leave Approver"],
	"TC Mitarbeitende": ["TC Mitarbeitende", "Employee", "Employee Self Service"],
	"TC Steuerberater": ["TC Steuerberater"],
}

LESEN = {"read": 1, "report": 1, "print": 1}
VOLL = {"read": 1, "write": 1, "create": 1, "report": 1, "print": 1, "email": 1}
NICHTS = {}

# (DocType, Rolle, Rechtestufe) -> Rechte. Ein leeres dict entzieht alle Rechte dieser Zeile.
REGELN = {
	# Sales User tragen SDR und Vertrieb: nur, was beide dürfen. Kein Export, kein Löschen.
	("Customer", "Sales User", 0): LESEN,
	("Quotation", "Sales User", 0): NICHTS,
	("Quotation", "Sales User", 1): NICHTS,
	("CRM Lead", "Sales User", 0): {**VOLL},
	("CRM Deal", "Sales User", 0): {**VOLL},
	("Contact", "Sales User", 0): {**VOLL},
	# Vertrieb (AE): Kunden anlegen (für „Gewonnen“), Angebote aus der Preisliste, Abrechnung lesen
	("Customer", "TC Vertrieb", 0): VOLL,
	("Quotation", "TC Vertrieb", 0): {**VOLL, "submit": 1},
	("Quotation", "TC Vertrieb", 1): LESEN,
	("Sales Invoice", "TC Vertrieb", 0): LESEN,
	("Payment Entry", "TC Vertrieb", 0): LESEN,
	("Subscription", "TC Vertrieb", 0): LESEN,
	("Item Price", "TC Vertrieb", 0): LESEN,
	# Onboarding und Support: Kunden, Kontakte, Projekte voll; Vertrag, Rechnungen, Zahlungen lesen
	("Customer", "TC Onboarding Support", 0): VOLL,
	("Subscription", "TC Onboarding Support", 0): LESEN,
	("Sales Invoice", "TC Onboarding Support", 0): LESEN,
	("Payment Entry", "TC Onboarding Support", 0): LESEN,
	("Item Price", "TC Onboarding Support", 0): LESEN,
	# Rabatt am Abo (Rechtestufe 1): setzen nur Geschäftsführung, lesen Buchhaltung
	("Subscription", "TC Geschäftsführung", 0): {**VOLL},
	("Subscription", "TC Geschäftsführung", 1): {"read": 1, "write": 1},
	("Subscription", "Accounts User", 1): {"read": 1},
	("Subscription", "Accounts Manager", 1): {"read": 1},
	("Item Price", "TC Geschäftsführung", 0): LESEN,
	("Item Price", "TC Buchhaltung", 0): LESEN,
	# Steuerberater: nur lesen, was der DATEV-Export braucht
	("Account", "TC Steuerberater", 0): LESEN,
	("GL Entry", "TC Steuerberater", 0): LESEN,
	("Sales Invoice", "TC Steuerberater", 0): LESEN,
	("Purchase Invoice", "TC Steuerberater", 0): LESEN,
	("Customer", "TC Steuerberater", 0): LESEN,
	("Supplier", "TC Steuerberater", 0): LESEN,
	("Company", "TC Steuerberater", 0): LESEN,
	("Fiscal Year", "TC Steuerberater", 0): LESEN,
	# BO-18 Telefonie: Onboarding und Support nehmen an und pflegen die Notiz; Vertrieb, SDR und
	# Geschäftsführung sehen Anrufe am Kunden. Anlegen nur über die Meldung von sipgate.
	("Call Log", "TC Onboarding Support", 0): {"read": 1, "write": 1, "report": 1, "print": 1},
	("Call Log", "TC Vertrieb", 0): LESEN,
	("Call Log", "TC SDR", 0): LESEN,
	("Call Log", "TC Geschäftsführung", 0): LESEN,
	# BO-15: Mahnungen bucht die Buchhaltung (Accounts User); Support liest sie für den Anruf
	("Dunning", "TC Onboarding Support", 0): LESEN,
	("Dunning", "TC Vertrieb", 0): LESEN,
}

# Felder des Abos, die nur die Geschäftsführung setzt (Rechtestufe 1)
ABO_RABATT_FELDER = ("apply_additional_discount", "additional_discount_percentage", "additional_discount_amount")

# Berichte, die zusätzliche Rollen sehen
BERICHTE = {"DATEV": ["TC Steuerberater"]}

# Module, die bewusst ausgeblendet sind (Plan, Apps und Module). Ausgeblendet ist kein Schutz.
MODULPROFIL = "TC Standard"
AUSGEBLENDET = [
	"Manufacturing",
	"Quality Management",
	"CRM",  # das alte CRM-Modul von ERPNext, ersetzt durch Frappe CRM
	"Maintenance",
	"Subcontracting",
	"Payroll",
	"Recruitment",
	"Performance",
	"Shift and Attendance",
	"Tax and Benefits",
]


def einrichten():
	_rollen()
	_profile()
	_abo_rabatt_felder()
	for (doctype, rolle, stufe), rechte in REGELN.items():
		recht(doctype, rolle, stufe, rechte)
	_berichte()
	_modulprofil()


def _rollen():
	for rolle in ROLLEN:
		if not frappe.db.exists("Role", rolle):
			frappe.get_doc({"doctype": "Role", "role_name": rolle, "desk_access": 1}).insert(ignore_permissions=True)


def _profile():
	for name, rollen in PROFILE.items():
		vorhanden = [r for r in rollen if frappe.db.exists("Role", r)]
		doc = frappe.get_doc("Role Profile", name) if frappe.db.exists("Role Profile", name) else frappe.new_doc("Role Profile")
		doc.role_profile = name
		if sorted(r.role for r in doc.get("roles", [])) == sorted(vorhanden) and not doc.is_new():
			continue
		doc.set("roles", [{"role": r} for r in vorhanden])
		doc.save(ignore_permissions=True)


def recht(doctype: str, rolle: str, stufe: int, rechte: dict):
	"""Setzt genau diese Rechte für Rolle und Rechtestufe; nicht genannte Arten sind aus."""
	if not frappe.db.exists("DocType", doctype) or not frappe.db.exists("Role", rolle):
		return
	setup_custom_perms(doctype)
	name = frappe.db.get_value("Custom DocPerm", {"parent": doctype, "role": rolle, "permlevel": stufe, "if_owner": 0})
	werte = {art: int(bool(rechte.get(art))) for art in RECHTE_ARTEN}
	if name:
		frappe.db.set_value("Custom DocPerm", name, werte)
	else:
		frappe.get_doc(
			{"doctype": "Custom DocPerm", "parent": doctype, "parenttype": "DocType", "parentfield": "permissions", "role": rolle, "permlevel": stufe, **werte}
		).insert(ignore_permissions=True)
	frappe.clear_cache(doctype=doctype)


def _abo_rabatt_felder():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for feld in ABO_RABATT_FELDER:
		if frappe.get_meta("Subscription").has_field(feld):
			make_property_setter("Subscription", feld, "permlevel", 1, "Int", validate_fields_for_doctype=False)


def _berichte():
	for bericht, rollen in BERICHTE.items():
		if not frappe.db.exists("Report", bericht):
			continue
		doc = frappe.get_doc("Report", bericht)
		vorhanden = {x.role for x in doc.roles}
		# Standardberichte lassen sich ohne Entwicklermodus nicht speichern (auf den Servern aus),
		# daher die Rollenzeilen direkt anlegen statt doc.save().
		for r in rollen:
			if r in vorhanden:
				continue
			zeile = frappe.new_doc("Has Role", parent_doc=doc, parentfield="roles")
			zeile.role = r
			zeile.idx = len(doc.roles) + 1
			zeile.db_insert()
			doc.roles.append(zeile)
		frappe.clear_cache(doctype="Report")


def _modulprofil():
	doc = frappe.get_doc("Module Profile", MODULPROFIL) if frappe.db.exists("Module Profile", MODULPROFIL) else frappe.new_doc("Module Profile")
	doc.module_profile_name = MODULPROFIL
	soll = sorted(m for m in AUSGEBLENDET if frappe.db.exists("Module Def", m))
	if not doc.is_new() and sorted(b.module for b in doc.block_modules) == soll:
		return
	doc.set("block_modules", [{"module": m} for m in soll])
	doc.save(ignore_permissions=True)
