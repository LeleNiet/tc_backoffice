import frappe
from frappe import _
from frappe.model.document import Document


class TCStartwert(Document):
	"""Verlauf der Startwerte: nur anhängen, nie ändern oder löschen (GoBD)."""

	def validate(self):
		if not self.is_new():
			frappe.throw(_("Gesetzte Startwerte werden nicht geändert."))

	def on_trash(self):
		frappe.throw(_("Gesetzte Startwerte werden nicht gelöscht."))
