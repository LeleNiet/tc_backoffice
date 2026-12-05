import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class TCZugangscheckliste(Document):
	"""Persönliche Checkliste beim Ein- oder Austritt (tc_backoffice.team).

	Entsteht automatisch am Mitarbeiter oder von Hand: Eine neue Checkliste ohne Punkte wird beim
	Speichern aus den gewählten Vorlagen gefüllt (vorbelegt aus den Rollen), beim Austritt dazu
	aus der Eintritts-Checkliste der Person.
	"""

	def before_insert(self):
		if not self.punkte:
			from tc_backoffice import team

			team.fuellen(self)

	def validate(self):
		self._doppelte_verhindern()
		alt = self.get_doc_before_save()
		vorher = {p.name: p.erledigt for p in alt.punkte} if alt else {}
		for punkt in self.punkte:
			if punkt.erledigt and not vorher.get(punkt.name):
				punkt.erledigt_von = punkt.erledigt_von or frappe.session.user
				punkt.erledigt_am = punkt.erledigt_am or now_datetime()
			elif not punkt.erledigt:
				punkt.erledigt_von = None
				punkt.erledigt_am = None
		self.status = "Erledigt" if self.punkte and all(p.erledigt for p in self.punkte) else "Offen"

	@frappe.whitelist()
	def punkte_uebernehmen(self) -> int:
		"""Knopf „Punkte aus Vorlagen übernehmen“: fehlende Punkte der gewählten Vorlagen anhängen."""
		from tc_backoffice import team

		self.check_permission("write")
		neu = team.punkte_ergaenzen(self)
		if neu:
			self.save()
		return neu

	def _doppelte_verhindern(self):
		andere = frappe.db.exists("TC Zugangscheckliste", {"mitarbeiter": self.mitarbeiter, "art": self.art, "name": ("!=", self.name)})
		if andere:
			frappe.throw(_("Für diesen Mitarbeiter gibt es schon die Checkliste {0}.").format(andere))
