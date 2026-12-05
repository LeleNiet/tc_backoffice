import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class TCPreisaenderung(Document):
	"""Preisliste ändern mit zweiter Person (Plan, Zwei-Personen-Regeln).

	Eine Person der Geschäftsführung legt den Antrag an, eine andere bucht ihn. Erst beim Buchen
	wird der Preis in die Preisliste geschrieben; direkt darf niemand außer der Technik Preise ändern.
	"""

	def validate(self):
		self.preis_neu = flt(self.preis_neu, 2)
		if self.preis_neu < 0:
			frappe.throw(_("Der neue Preis darf nicht negativ sein."))
		self.preis_alt = flt(
			frappe.db.get_value("Item Price", {"item_code": self.artikel, "price_list": self.preisliste}, "price_list_rate"), 2
		)

	def before_submit(self):
		if frappe.session.user == self.owner:
			frappe.throw(_("Eine Preisänderung bucht eine zweite Person, nicht wer sie angelegt hat."))
		self.freigegeben_von = frappe.session.user

	def on_submit(self):
		name = frappe.db.get_value("Item Price", {"item_code": self.artikel, "price_list": self.preisliste})
		if name:
			preis = frappe.get_doc("Item Price", name)
		else:
			preis = frappe.get_doc(
				{
					"doctype": "Item Price",
					"item_code": self.artikel,
					"price_list": self.preisliste,
					"uom": frappe.db.get_value("Item", self.artikel, "stock_uom"),
				}
			)
		preis.price_list_rate = self.preis_neu
		preis.flags.ignore_permissions = True
		preis.save()
		self.add_comment("Info", _("Preis von {0} auf {1} geändert.").format(self.preis_alt, self.preis_neu))
