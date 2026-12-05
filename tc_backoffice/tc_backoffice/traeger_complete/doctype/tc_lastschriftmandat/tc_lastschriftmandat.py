import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, today


class TCLastschriftmandat(Document):
	"""Eintrag im Mandatsverzeichnis. Status setzt nur tc_backoffice.lastschrift."""

	def on_trash(self):
		# Aufbewahrung: mindestens 14 Monate nach dem letzten Einzug (Vorgabe von Revolut).
		if self.status != "Angefragt" and (not self.aufbewahren_bis or getdate(self.aufbewahren_bis) >= getdate(today())):
			frappe.throw(
				_("Das Mandat {0} ist bis {1} aufzubewahren.").format(
					self.name, frappe.format(self.aufbewahren_bis, "Date") if self.aufbewahren_bis else _("unbestimmt")
				)
			)
