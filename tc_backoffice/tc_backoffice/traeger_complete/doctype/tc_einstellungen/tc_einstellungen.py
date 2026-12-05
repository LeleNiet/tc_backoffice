import frappe
import frappe.utils
from frappe import _
from frappe.model.document import Document


class TCEinstellungen(Document):
	"""Zentrale Einstellungen des Backoffice. Werte des Plans vom 4.12.2026 als Vorgabe."""

	def validate(self):
		self._vorgaben_fuer_neue_felder()
		if not 0 <= (self.jahresvertrag_nachlass or 0) < 100:
			frappe.throw(_("Der Nachlass muss zwischen 0 und unter 100 % liegen."))
		if (self.jahresvertrag_monate or 0) < 1:
			frappe.throw(_("Die Laufzeit des Jahresvertrags muss mindestens einen Monat betragen."))
		if (self.jahresvertrag_verlaengerung or 0) < 0:
			frappe.throw(_("Die Verlängerung des Jahresvertrags darf nicht negativ sein."))
		if (self.rechnung_obergrenze or 0) <= 0:
			frappe.throw(_("Die Obergrenze je Rechnung muss größer als 0 sein."))
		if not 0 <= (self.abweichung_vormonat or 0) <= 1000:
			frappe.throw(_("Die zulässige Abweichung muss zwischen 0 und 1000 % liegen."))
		if not 10000 <= (self.debitor_start or 0) <= 69999:
			frappe.throw(_("Die erste Debitorennummer muss im DATEV-Bereich 10000 bis 69999 liegen."))
		if self.revolut_lastschrift_aktiv and not self.revolut_aktiv:
			frappe.throw(_("Die Lastschrift setzt die Anbindung an Revolut voraus."))
		self._lastschrift()
		# BO-17: Belege enthalten Geschäftsdaten, verarbeitet wird bei Bedrock und Vertex nur in der EU.
		# Die Claude API (Entscheidung 5.12.2026) dient nur dem Test mit Testdaten.
		if self.ki_anbieter != "Claude API" and not ki_region_in_eu(self.ki_region):
			frappe.throw(
				_("Die KI darf nur in einer EU-Region laufen (z. B. eu-central-1, eu, europe-west3).")
			)
		if (self.beleg_toleranz or 0) < 0:
			frappe.throw(_("Die Rundungstoleranz darf nicht negativ sein."))
		if not 0 <= (self.eintritt_vorlauf_werktage or 0) <= 30:
			frappe.throw(_("Der Vorlauf für das Frappe-Konto muss zwischen 0 und 30 Werktagen liegen."))
		if not 0 <= (self.austritt_sperre_tage or 0) <= 30:
			frappe.throw(_("Die Sperre nach dem Austritt muss zwischen 0 und 30 Tagen liegen."))
		# BO-15: Mahnstufen
		if (self.mahnung_erinnerung_tage or 0) < 1:
			frappe.throw(_("Die Zahlungserinnerung kommt frühestens einen Tag nach der Fälligkeit."))
		if (self.mahnung_abstand_tage or 0) < 1 or (self.mahnung_vorschlag_tage or 0) < 0:
			frappe.throw(_("Der Abstand der Mahnstufen muss mindestens einen Tag betragen, der Vorschlag darf nicht davor liegen."))
		self._buchbare_zeit()

	def _lastschrift(self):
		"""BO-16: Grenzen der Lastschrift über Revolut."""
		if (self.mandat_aufbewahrung_monate or 0) < 14:
			frappe.throw(_("Mandate sind mindestens 14 Monate nach dem letzten Einzug aufzubewahren."))
		if (self.mandat_betrag or 0) <= 0:
			frappe.throw(_("Der Betrag bei Erteilung des Mandats muss größer als 0 sein."))
		if (self.mandat_link_gueltig_tage or 0) < 1:
			frappe.throw(_("Der Link zum Mandat muss mindestens einen Tag gültig sein."))
		for feld in ("lastschrift_gebuehr_prozent", "lastschrift_gebuehr_hoechstens", "lastschrift_gebuehr_fest"):
			if (self.get(feld) or 0) < 0:
				frappe.throw(_("{0} darf nicht negativ sein.").format(self.meta.get_label(feld)))
		if self.revolut_merchant_url and not self.revolut_merchant_url.startswith("https://"):
			frappe.throw(_("Die Adresse der Merchant API muss mit https:// beginnen."))

	def _buchbare_zeit(self):
		"""BO-18: buchbare Zeit für Termine als HH:MM, Beginn vor Ende."""
		werte = []
		for feld in ("graph_tag_beginn", "graph_tag_ende"):
			text = (self.get(feld) or "").strip()
			teile = text.split(":")
			gueltig = len(teile) == 2 and all(t.isdigit() for t in teile)
			stunde, minute = (int(teile[0]), int(teile[1])) if gueltig else (-1, -1)
			if not (0 <= stunde < 24 and 0 <= minute < 60):
				frappe.throw(_("{0}: bitte als HH:MM angeben.").format(self.meta.get_label(feld)))
			werte.append(stunde * 60 + minute)
		if werte[0] >= werte[1]:
			frappe.throw(_("Die buchbare Zeit für Termine muss vor ihrem Ende beginnen."))

	def _vorgaben_fuer_neue_felder(self):
		"""Felder, die nach dem ersten Speichern hinzukamen, haben in der Datenbank noch keinen Wert."""
		for feld in self.meta.fields:
			if feld.default and feld.reqd and self.get(feld.fieldname) in (None, ""):
				self.set(feld.fieldname, frappe.utils.cast(feld.fieldtype, feld.default))


def vorgaben_eintragen() -> list[str]:
	"""Für Felder, die nach dem ersten Speichern hinzukamen, steht in tabSingles noch keine Zeile.
	Dann gilt die Vorgabe des Feldes; ein bewusst gesetzter Wert (auch 0 oder leer) bleibt stehen.
	Gibt die eingetragenen Felder zurück."""
	singles = frappe.qb.DocType("Singles")
	gesetzt = {
		z[0] for z in frappe.qb.from_(singles).select(singles.field).where(singles.doctype == "TC Einstellungen").run()
	}
	if not gesetzt:
		return []  # noch nie gespeichert: das erste Laden setzt alle Vorgaben selbst
	eingetragen = []
	for feld in frappe.get_meta("TC Einstellungen").fields:
		if feld.default and feld.fieldname not in gesetzt and feld.fieldtype not in frappe.model.no_value_fields:
			frappe.db.set_single_value("TC Einstellungen", feld.fieldname, frappe.utils.cast(feld.fieldtype, feld.default))
			eingetragen.append(feld.fieldname)
	if eingetragen:
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
	return eingetragen


def ki_region_in_eu(region: str | None) -> bool:
	"""EU-Regionen von Bedrock (eu-…) und Vertex (eu, europe-…)."""
	region = (region or "").strip().lower()
	return region == "eu" or region.startswith(("eu-", "europe-"))


def einstellungen() -> "TCEinstellungen":
	"""Gelesene Einstellungen, im Cache von Frappe."""
	return frappe.get_cached_doc("TC Einstellungen")


def dienst_aktiv(dienst: str) -> bool:
	"""Schalter eines externen Dienstes, z. B. dienst_aktiv("produkt")."""
	return bool(einstellungen().get(f"{dienst}_aktiv"))
