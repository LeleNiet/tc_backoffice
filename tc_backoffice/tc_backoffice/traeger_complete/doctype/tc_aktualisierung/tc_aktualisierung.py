import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_datetime

from tc_backoffice.neuigkeiten import reiner_text

INHALT = ("beginn", "ende", "hinweis")


class TCAktualisierung(Document):
	"""Geplante Aktualisierung: Entwurf → eingetragen → abgesagt (oder ersetzt durch ein neues Zeitfenster)."""

	def validate(self):
		self.hinweis = reiner_text(self.hinweis, _("Hinweis"), 500)
		if get_datetime(self.ende) <= get_datetime(self.beginn):
			frappe.throw(_("Das Ende muss nach dem Beginn liegen."))
		if self.is_new():
			self.zustand = "Entwurf"
			return
		vorher = self.get_doc_before_save()
		if vorher and not self.flags.tc_aktion and vorher.zustand != self.zustand:
			frappe.throw(_("Der Zustand ändert sich nur über „Eintragen“ und „Absagen“."))
		if vorher and vorher.zustand != "Entwurf" and any(self.has_value_changed(f) for f in INHALT):
			frappe.throw(_("Geändert wird nur ein Entwurf. Für ein neues Zeitfenster einen neuen Eintrag anlegen."))

	def on_trash(self):
		if self.zustand != "Entwurf":
			frappe.throw(_("Gelöscht wird nur ein Entwurf."))
