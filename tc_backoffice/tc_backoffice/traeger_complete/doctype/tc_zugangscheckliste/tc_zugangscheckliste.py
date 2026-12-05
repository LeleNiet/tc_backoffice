import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class TCZugangscheckliste(Document):
	"""Checkliste beim Ein- oder Austritt. Entsteht aus dem Mitarbeiter (tc_backoffice.team)."""

	def validate(self):
		self._doppelte_verhindern()
		vorher = {p.name: p.erledigt for p in self.get_doc_before_save().punkte} if self.get_doc_before_save() else {}
		for punkt in self.punkte:
			if punkt.erledigt and not vorher.get(punkt.name):
				punkt.erledigt_von = punkt.erledigt_von or frappe.session.user
				punkt.erledigt_am = punkt.erledigt_am or now_datetime()
			elif not punkt.erledigt:
				punkt.erledigt_von = None
				punkt.erledigt_am = None
		self.status = "Erledigt" if self.punkte and all(p.erledigt for p in self.punkte) else "Offen"

	def _doppelte_verhindern(self):
		andere = frappe.db.exists("TC Zugangscheckliste", {"mitarbeiter": self.mitarbeiter, "art": self.art, "name": ("!=", self.name)})
		if andere:
			frappe.throw(_("Für diesen Mitarbeiter gibt es schon die Checkliste {0}.").format(andere))
