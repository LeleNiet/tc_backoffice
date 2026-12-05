import frappe
from frappe import _
from frappe.model.document import Document


class TCEinschraenkung(Document):
	"""Verlauf der Einschränkungen: nur anhängen, nie ändern oder löschen."""

	def validate(self):
		if not self.is_new():
			frappe.throw(_("Einträge im Verlauf der Einschränkungen werden nicht geändert."))

	def on_trash(self):
		frappe.throw(_("Einträge im Verlauf der Einschränkungen werden nicht gelöscht."))
