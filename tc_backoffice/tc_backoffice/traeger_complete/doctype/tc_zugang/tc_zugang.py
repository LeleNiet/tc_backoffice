import frappe
from frappe import _
from frappe.model.document import Document


class TCZugang(Document):
	"""Ein Zugang der Checkliste beim Ein- und Austritt (z. B. Microsoft 365, GitHub)."""

	def validate(self):
		if not (self.bei_eintritt or self.bei_austritt):
			frappe.throw(_("Ein Zugang gilt beim Eintritt, beim Austritt oder bei beidem."))
		if (self.frist_tage or 0) < 0:
			frappe.throw(_("Die Frist darf nicht negativ sein."))
