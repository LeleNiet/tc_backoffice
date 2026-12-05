import frappe
from frappe import _
from frappe.model.document import Document


class TCEinschraenkungsvorschlag(Document):
	"""Vorschlag „nur lesen“ nach der 2. Mahnung (BO-15). Ändern nur über tc_backoffice.mahnung."""

	def on_trash(self):
		frappe.throw(_("Vorschläge zur Einschränkung werden nicht gelöscht."))
