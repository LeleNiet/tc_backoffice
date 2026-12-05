import frappe
from frappe.model.document import Document

from tc_backoffice import plattform


class TCPaket(Document):
	"""Eines der drei Pakete. Der Stand gilt im Produkt; hier wird er gepflegt und gezeigt."""

	@property
	def artikel(self):
		from tc_backoffice.abrechnung import PAKET_ARTIKEL

		return PAKET_ARTIKEL.get(self.paket)

	@property
	def preis_je_ue(self):
		from tc_backoffice.einrichtung.grunddaten import PREISLISTE

		if not self.artikel:
			return None
		return frappe.db.get_value("Item Price", {"item_code": self.artikel, "price_list": PREISLISTE, "selling": 1}, "price_list_rate")

	def validate(self):
		plattform.pakete_pruefen(self)

	def on_update(self):
		plattform.paket_gespeichert(self)

	def on_trash(self):
		frappe.throw(frappe._("Die drei Pakete gibt es immer. Ändern Sie Name, Beschreibung oder Funktionen."))
