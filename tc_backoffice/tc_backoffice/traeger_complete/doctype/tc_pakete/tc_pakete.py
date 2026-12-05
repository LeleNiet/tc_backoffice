import frappe
from frappe.model.document import Document

from tc_backoffice import plattform


def _preis(paket: str):
	from tc_backoffice.abrechnung import PAKET_ARTIKEL
	from tc_backoffice.einrichtung.grunddaten import PREISLISTE

	return frappe.db.get_value("Item Price", {"item_code": PAKET_ARTIKEL[paket], "price_list": PREISLISTE, "selling": 1}, "price_list_rate")


class TCPakete(Document):
	"""Die drei Pakete des Produkts mit Funktion je Paket. Der Stand gilt im Produkt; hier wird er gepflegt."""

	@property
	def basic_preis(self):
		return _preis("basic")

	@property
	def premium_preis(self):
		return _preis("premium")

	@property
	def ultra_preis(self):
		return _preis("ultra")

	def validate(self):
		plattform.pakete_pruefen(self)

	def on_update(self):
		plattform.pakete_gespeichert(self)
