import frappe
from frappe import _
from frappe.model.document import Document


class TCNutzungsmeldung(Document):
	"""Meldung des Produkts: Mandant und Monat eindeutig, Inhalt nie geändert."""

	def validate(self):
		if not self.is_new():
			frappe.throw(_("Eine Nutzungsmeldung wird nicht geändert."))
		if frappe.db.exists("TC Nutzungsmeldung", {"kundennummer": self.kundennummer, "monat": self.monat}):
			frappe.throw(
				_("Für {0} gibt es schon eine Nutzungsmeldung für {1}.").format(self.kundennummer, self.monat),
				frappe.DuplicateEntryError,
			)

	def on_trash(self):
		frappe.throw(_("Eine Nutzungsmeldung wird nicht gelöscht."))
