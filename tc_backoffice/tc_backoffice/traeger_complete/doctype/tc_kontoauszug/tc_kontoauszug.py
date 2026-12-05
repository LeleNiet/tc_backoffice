import frappe
from frappe import _
from frappe.model.document import Document

from tc_backoffice.bank_belege import kontoauszug, umsaetze


class TCKontoauszug(Document):
	@frappe.whitelist()
	def einlesen(self):
		"""Liest den CAMT.053-Auszug; vorhandene Umsätze werden übersprungen, nichts wird gebucht."""
		self.check_permission("write")
		if self.status == "Eingelesen":
			frappe.throw(_("Der Auszug ist schon eingelesen."))
		datei = frappe.get_doc("File", {"file_url": self.datei})
		try:
			liste = kontoauszug.lesen(datei.get_content())
		except kontoauszug.AuszugFehler as fehler:
			self.status, self.fehler = "Fehler", str(fehler)
			self.save()
			return
		neu = doppelt = 0
		for umsatz in liste:
			if umsaetze.anlegen(self.bank_account, umsatz):
				neu += 1
			else:
				doppelt += 1
		self.status, self.anzahl_neu, self.anzahl_doppelt, self.fehler = "Eingelesen", neu, doppelt, None
		self.save()
