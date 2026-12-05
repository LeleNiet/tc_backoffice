from frappe.model.document import Document

from tc_backoffice import plattform


class TCKIEinstellungen(Document):
	"""Smart (KI im Produkt) für alle Träger. Der Stand gilt im Produkt; hier wird er gepflegt und gezeigt."""

	def validate(self):
		plattform.ki_pruefen(self)

	def on_update(self):
		plattform.ki_gespeichert(self)
