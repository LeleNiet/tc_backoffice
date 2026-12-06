import frappe
from frappe import _
from frappe.model.document import Document

from tc_backoffice.neuigkeiten import wartung_pruefen

INHALT = ("beginn", "ende", "hinweis")


class TCAktualisierung(Document):
	"""Geplante Aktualisierung: Entwurf → angekündigt → zurückgenommen (oder ersetzt durch ein neues Fenster).

	Wie in der Plattform gibt es immer nur eine Ankündigung; der Vorlauf ist eine eigene Plattform-Einstellung.
	"""

	def validate(self):
		vorher = None if self.is_new() else self.get_doc_before_save()
		inhalt_neu = vorher is None or any(self.has_value_changed(f) for f in INHALT)
		if vorher and vorher.zustand != "Entwurf" and inhalt_neu:
			frappe.throw(_("Geändert wird nur ein Entwurf. Für ein neues Zeitfenster einen neuen Eintrag anlegen."))
		wartung_pruefen(self, inhalt_neu)
		if self.is_new():
			self.zustand = "Entwurf"
			return
		if vorher and not self.flags.tc_aktion and vorher.zustand != self.zustand:
			frappe.throw(_("Der Zustand ändert sich nur über „Ankündigen“ und „Zurücknehmen“."))

	def on_trash(self):
		if self.zustand != "Entwurf":
			frappe.throw(_("Gelöscht wird nur ein Entwurf."))
