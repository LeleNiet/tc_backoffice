from frappe.model.document import Document


class TCMandantenstatus(Document):
	def on_update(self):
		# BO-10: Paket und Stichtag aus dem Produkt am Abo eintragen
		from tc_backoffice.wechsel import abo_nachziehen

		abo_nachziehen(self)
