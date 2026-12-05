from frappe.model.document import Document

from tc_backoffice import plattform_einstellungen


class TCPlattformEinstellungen(Document):
	"""Plattform-Einstellungen für alle Träger (Regeln für Pakete, gesperrte E-Mail-Domains, Wetter). Der Stand gilt im Produkt."""

	def validate(self):
		plattform_einstellungen.pruefen(self)

	def on_update(self):
		plattform_einstellungen.gespeichert(self)
