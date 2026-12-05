import frappe
from frappe import _
from frappe.model.document import Document


class TCChecklistenvorlage(Document):
	"""Vorlage je Rolle (Rollenprofil) oder für alle für die Checklisten beim Ein- und Austritt."""

	def validate(self):
		if self.fuer_alle:
			self.rollenprofil = None
		elif not self.rollenprofil:
			frappe.throw(_("Bitte eine Rolle wählen oder „Für alle Mitarbeitenden“ setzen."))
		elif frappe.db.exists("TC Checklistenvorlage", {"rollenprofil": self.rollenprofil, "name": ("!=", self.name)}):
			frappe.throw(_("Für die Rolle {0} gibt es schon eine Vorlage.").format(self.rollenprofil))
		for punkt in self.punkte:
			if not (punkt.aufgabe_eintritt or punkt.aufgabe_austritt):
				frappe.throw(_("Zeile {0}: Aufgabe beim Eintritt oder beim Austritt fehlt.").format(punkt.idx))
			if (punkt.frist_austritt_tage or 0) < 0:
				frappe.throw(_("Zeile {0}: Die Frist darf nicht negativ sein.").format(punkt.idx))
