from frappe.model.document import Document


class TCLastschrift(Document):
	"""Einzug einer Rechnung. Status setzt nur tc_backoffice.lastschrift."""
