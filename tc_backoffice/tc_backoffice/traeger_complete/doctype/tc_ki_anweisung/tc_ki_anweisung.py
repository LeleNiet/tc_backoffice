from frappe.model.document import Document

from tc_backoffice import plattform


class TCKIAnweisung(Document):
	"""Fassung der Anweisungen an Smart: Entwurf hier, veröffentlicht im Produkt (nur mit grünem Prüfstand)."""

	def validate(self):
		plattform.anweisung_pruefen(self)

	def on_trash(self):
		plattform.anweisung_loeschen(self)
