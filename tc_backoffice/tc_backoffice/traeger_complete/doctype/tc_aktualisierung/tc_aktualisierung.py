import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_datetime

from tc_backoffice.neuigkeiten import FENSTER_STUNDEN, HINWEIS_LAENGE, TELEFON, VORLAUF, VORLAUF_VORSCHLAG, reiner_text

INHALT = ("beginn", "ende", "hinweis", "vorlauf_stunden")


class TCAktualisierung(Document):
	"""Geplante Aktualisierung: Entwurf → eingetragen → abgesagt (oder ersetzt durch ein neues Zeitfenster)."""

	def validate(self):
		self.hinweis = reiner_text(self.hinweis, _("Hinweis"), HINWEIS_LAENGE)
		if TELEFON.search(self.hinweis):
			frappe.throw(_("Hinweis: Bitte keine Telefonnummern eintragen."))
		# Nur im Entwurf: Ein schon eingetragenes Zeitfenster aus der Zeit vor diesem Feld bleibt, wie es ist
		if self.is_new() or (self.get_doc_before_save() or self).zustand == "Entwurf":
			self.vorlauf_stunden = self.vorlauf_stunden or VORLAUF_VORSCHLAG
			if not VORLAUF[0] <= self.vorlauf_stunden <= VORLAUF[1]:
				frappe.throw(_("Vorlauf der Ankündigung: zwischen {0} und {1} Stunden.").format(*VORLAUF))
		if get_datetime(self.ende) <= get_datetime(self.beginn):
			frappe.throw(_("Das Ende muss nach dem Beginn liegen."))
		if (get_datetime(self.ende) - get_datetime(self.beginn)).total_seconds() > FENSTER_STUNDEN * 3600:
			frappe.throw(_("Ein Zeitfenster dauert höchstens {0} Stunden.").format(FENSTER_STUNDEN))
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
