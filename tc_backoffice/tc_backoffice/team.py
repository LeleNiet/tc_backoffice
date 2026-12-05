"""BO-19: Ein- und Austritt (Plan, Team: Ein- und Austritt).

Eintritt: Wird ein Mitarbeiter angelegt, entsteht die Checkliste „Eintritt“ aus den Vorlagen
seiner Rollenprofile. Das Frappe-Konto entsteht automatisch ab einer einstellbaren Zahl von
Werktagen vor dem Startdatum (Vorgabe 5), mit den Rollenprofilen der Stelle.

Checklisten: Vorlagen je Rolle (TC Checklistenvorlage) ergeben beim Eintritt die persönliche
Checkliste, die je Person angepasst wird. Beim Austritt wird genau diese Liste rückwärts
durchgegangen, dazu kommen die allgemeinen Austrittspunkte der Vorlagen.

Austritt: Sobald am Mitarbeiter ein Austrittsdatum steht, entsteht die Checkliste „Austritt“.
Am Stichtag wird das Frappe-Konto deaktiviert, beim Speichern sofort oder durch den täglichen Lauf.

Rollenprofile: am Mitarbeiter (Feld „Rollenprofile“), sonst an der Stelle (Designation).
Profile mit der Rolle System Manager vergibt nie das System, sondern die Technik von Hand.
Erweiterung nur über Hooks und eigene DocTypes; ERPNext und HRMS bleiben unverändert.
"""

import frappe
from frappe import _
from frappe.permissions import add_user_permission
from frappe.sessions import clear_sessions
from frappe.utils import add_days, getdate, now_datetime, today, validate_email_address

from tc_backoffice.einrichtung.rechte import MODULPROFIL

CHECKLISTE = "TC Zugangscheckliste"
NUR_VON_HAND = {"System Manager", "Administrator"}
STUFEN = ["Support", "Verwaltung", "Löschen"]
IT = "TC Technik"

KONTO_ANLEGEN = "Frappe-Konto anlegen (automatisch, Rollenprofile der Stelle)"
KONTO_SPERREN = "Frappe-Konto deaktivieren (automatisch am Stichtag)"


# --- Einstellungen ------------------------------------------------------------------------------


def _einstellung(feld: str, vorgabe):
	wert = frappe.db.get_single_value("TC Einstellungen", feld)
	return vorgabe if wert is None else wert


def vorlauf_werktage() -> int:
	return int(_einstellung("eintritt_vorlauf_werktage", 5))


def sperre_nach_tagen() -> int:
	return int(_einstellung("austritt_sperre_tage", 0) or 0)


def werktage_vorher(datum, anzahl: int):
	"""Datum `anzahl` Werktage (Montag bis Freitag) vor `datum`."""
	tag = getdate(datum)
	while anzahl > 0:
		tag = add_days(tag, -1)
		if tag.weekday() < 5:
			anzahl -= 1
	return getdate(tag)


def konto_faellig_ab(employee):
	return werktage_vorher(employee.date_of_joining, vorlauf_werktage())


def sperre_ab(employee):
	return getdate(add_days(employee.relieving_date, sperre_nach_tagen()))


# --- Rollenprofile ------------------------------------------------------------------------------


def rollenprofile_fuer(employee) -> list[str]:
	"""Rollenprofile am Mitarbeiter, sonst an seiner Stelle."""
	eigene = [z.rollenprofil for z in employee.get("tc_rollenprofile") or []]
	if eigene:
		return eigene
	if employee.designation and frappe.db.exists("Designation", employee.designation):
		stelle = frappe.get_doc("Designation", employee.designation)
		return [z.rollenprofil for z in stelle.get("tc_rollenprofile") or []]
	return []


def nur_von_hand(profil: str) -> bool:
	"""Profile mit Administratorrechten vergibt nie das System."""
	rollen = frappe.get_all("Has Role", filters={"parenttype": "Role Profile", "parent": profil}, pluck="role")
	return bool(NUR_VON_HAND & set(rollen))


def betreiber_stufe(profile: list[str]) -> str:
	stufen = [frappe.db.get_value("Role Profile", p, "tc_betreiber_stufe") for p in profile]
	stufen = [s for s in stufen if s in STUFEN]
	return max(stufen, key=STUFEN.index) if stufen else ""


# --- Checkliste ---------------------------------------------------------------------------------


def checkliste(employee: str, art: str):
	name = frappe.db.exists(CHECKLISTE, {"mitarbeiter": employee, "art": art})
	return frappe.get_doc(CHECKLISTE, name) if name else None


def checkliste_anlegen(employee, art: str):
	"""Persönliche Checkliste anlegen; die Punkte füllt `fuellen` beim Speichern."""
	doc = frappe.new_doc(CHECKLISTE)
	doc.update({"art": art, "mitarbeiter": employee.name})
	doc.insert(ignore_permissions=True)
	return doc


def vorlagen_fuer(profile: list[str]) -> list[str]:
	"""Aktive Vorlagen: zuerst die für alle, dann je Rolle in der Reihenfolge der Profile."""
	alle = frappe.get_all("TC Checklistenvorlage", filters={"aktiv": 1, "fuer_alle": 1}, order_by="name asc", pluck="name")
	je_rolle = []
	for profil in profile:
		je_rolle += frappe.get_all("TC Checklistenvorlage", filters={"aktiv": 1, "fuer_alle": 0, "rollenprofil": profil}, pluck="name")
	return list(dict.fromkeys(alle + je_rolle))


@frappe.whitelist()
def vorlagen_vorschlag(mitarbeiter: str) -> list[str]:
	"""Vorlagen aus den Rollen des Mitarbeiters, für die Vorbelegung in der Maske."""
	frappe.has_permission(CHECKLISTE, "create", throw=True)
	return vorlagen_fuer(rollenprofile_fuer(frappe.get_doc("Employee", mitarbeiter)))


def fuellen(doc):
	"""Kopf und Punkte einer neuen Checkliste. Ohne gewählte Vorlagen gelten die der Rollen."""
	employee = frappe.get_doc("Employee", doc.mitarbeiter)
	profile = rollenprofile_fuer(employee)
	eintritt = doc.art == "Eintritt"
	stichtag = employee.date_of_joining if eintritt else employee.relieving_date
	doc.update(
		{
			"stichtag": getdate(stichtag) if stichtag else None,
			"konto": employee.user_id,
			"rollenprofile": ", ".join(profile),
			"betreiber_stufe": betreiber_stufe(profile),
		}
	)
	if not doc.get("vorlagenwahl"):
		doc.set("vorlagenwahl", [{"vorlage": v} for v in vorlagen_fuer(profile)])
	doc.append(
		"punkte",
		{
			"bereich": "Konten und Zugänge",
			"aufgabe": KONTO_ANLEGEN if eintritt else KONTO_SPERREN,
			"verantwortlich": IT,
			"automatisch": 1,
			"faellig": doc.stichtag,
		},
	)
	punkte_ergaenzen(doc)


def punkte_ergaenzen(doc) -> int:
	"""Fehlende Punkte aus den gewählten Vorlagen anhängen; vorhandene bleiben, wie sie sind.

	Eintritt: die Punkte „beim Eintritt“ der Vorlagen.
	Austritt: jeder Punkt der persönlichen Eintritts-Checkliste mit seiner Aufgabe beim Austritt
	(eigene Punkte ohne solche Aufgabe als „Rückgängig machen: …“), dazu die Punkte der Vorlagen,
	die es nur beim Austritt gibt. Ohne Eintritts-Checkliste alle Austrittspunkte der Vorlagen.
	"""
	eintritt = doc.art == "Eintritt"
	stichtag = getdate(doc.stichtag) if doc.stichtag else None
	gesehen = {p.aufgabe for p in doc.punkte}
	vorher = len(doc.punkte)

	def anhaengen(punkt: dict, frist: int = 0):
		if punkt["aufgabe"] in gesehen:
			return
		gesehen.add(punkt["aufgabe"])
		doc.append("punkte", {**punkt, "faellig": add_days(stichtag, frist) if stichtag else None})

	quelle = None if eintritt else checkliste(doc.mitarbeiter, "Eintritt")
	if quelle:
		doc.eintritt = quelle.name
		for p in quelle.punkte:
			if p.automatisch:
				continue
			aufgabe = p.aufgabe_austritt or (None if p.vorlage else _("Rückgängig machen: {0}").format(p.aufgabe))
			if not aufgabe:
				continue
			anhaengen(
				{
					"bereich": p.bereich,
					"aufgabe": aufgabe,
					"verantwortlich": p.verantwortlich,
					"vorlage": p.vorlage,
					"bemerkung": None if p.erledigt else _("Beim Eintritt nicht erledigt."),
				},
				p.frist_austritt_tage or 0,
			)
	for zeile in doc.get("vorlagenwahl") or []:
		name = zeile.vorlage
		for p in frappe.get_doc("TC Checklistenvorlage", name).punkte:
			if eintritt and p.aufgabe_eintritt:
				anhaengen(
					{
						"bereich": p.bereich,
						"aufgabe": p.aufgabe_eintritt,
						"aufgabe_austritt": p.aufgabe_austritt,
						"frist_austritt_tage": p.frist_austritt_tage,
						"verantwortlich": p.verantwortlich,
						"vorlage": name,
					}
				)
			elif not eintritt and p.aufgabe_austritt and (not quelle or not p.aufgabe_eintritt):
				anhaengen(
					{"bereich": p.bereich, "aufgabe": p.aufgabe_austritt, "verantwortlich": p.verantwortlich, "vorlage": name},
					p.frist_austritt_tage or 0,
				)
	return len(doc.punkte) - vorher


@frappe.whitelist()
def erhalten(mitarbeiter: str) -> list[dict]:
	"""Was die Person beim Eintritt bekommen hat (erledigte Punkte mit Aufgabe beim Austritt) und ob es entzogen ist."""
	frappe.has_permission(CHECKLISTE, "read", throw=True)
	quelle = checkliste(mitarbeiter, "Eintritt")
	if not quelle:
		return []
	austritt = checkliste(mitarbeiter, "Austritt")
	erledigt_beim_austritt = {p.aufgabe for p in austritt.punkte if p.erledigt} if austritt else set()
	zeilen = []
	for p in quelle.punkte:
		if not p.erledigt or p.automatisch:
			continue
		rueckgabe = p.aufgabe_austritt or (None if p.vorlage else _("Rückgängig machen: {0}").format(p.aufgabe))
		if not rueckgabe:
			continue
		zeilen.append(
			{
				"bereich": p.bereich,
				"aufgabe": p.aufgabe,
				"erhalten_am": p.erledigt_am,
				"rueckgabe": rueckgabe,
				"entzogen": rueckgabe in erledigt_beim_austritt,
			}
		)
	return zeilen


def _automatisch(doc, erledigt: bool = False, bemerkung: str | None = None, konto: str | None = None):
	punkt = next((p for p in doc.punkte if p.automatisch), None)
	if punkt is None:
		return
	if konto:
		doc.konto = konto
	if erledigt and not punkt.erledigt:
		punkt.update({"erledigt": 1, "erledigt_von": "Administrator", "erledigt_am": now_datetime()})
	punkt.bemerkung = bemerkung
	doc.save(ignore_permissions=True)


# --- Hook am Mitarbeiter ------------------------------------------------------------------------


def mitarbeiter_gespeichert(doc, method=None):
	"""Hook an Employee.on_update (läuft auch beim Anlegen)."""
	if frappe.flags.in_import or frappe.flags.in_migrate or frappe.flags.in_install:
		return  # Übernahme von Bestandsdaten löst keinen Ein- oder Austritt aus
	if doc.flags.in_insert and doc.status == "Active" and not checkliste(doc.name, "Eintritt"):
		checkliste_anlegen(doc, "Eintritt")
	eintritt_pruefen(doc)
	austritt_pruefen(doc)


def eintritt_pruefen(employee, heute=None):
	"""Legt das Frappe-Konto an, wenn die Eintritts-Checkliste es verlangt und der Vorlauf erreicht ist."""
	liste = checkliste(employee.name, "Eintritt")
	if not liste or employee.status != "Active":
		return
	punkt = next((p for p in liste.punkte if p.automatisch), None)
	if punkt is None or punkt.erledigt:
		return
	if employee.user_id:
		_automatisch(liste, erledigt=True, bemerkung=_("Konto war schon verknüpft."), konto=employee.user_id)
		return
	if getdate(heute or today()) < konto_faellig_ab(employee):
		return

	profile = rollenprofile_fuer(employee)
	automatisch = [p for p in profile if not nur_von_hand(p)]
	von_hand = [p for p in profile if p not in automatisch]
	mail = employee.company_email or employee.prefered_email
	fehler = None
	if not automatisch:
		fehler = _("Kein Rollenprofil an Mitarbeiter oder Stelle. Konto wird angelegt, sobald eines eingetragen ist.")
	elif not mail or not validate_email_address(mail):
		fehler = _("Firmen-E-Mail fehlt am Mitarbeiter. Konto wird angelegt, sobald sie eingetragen ist.")
	elif frappe.db.exists("User", mail):
		fehler = _("Ein Konto mit {0} besteht schon. Bitte von Hand prüfen und verknüpfen.").format(mail)
	if fehler:
		if punkt.bemerkung != fehler:
			_automatisch(liste, bemerkung=fehler)
		return

	user = konto_anlegen(employee, mail, automatisch)
	bemerkung = _("Von Hand zu vergeben: {0}").format(", ".join(von_hand)) if von_hand else None
	_automatisch(liste, erledigt=True, bemerkung=bemerkung, konto=user)
	frappe.get_doc("Employee", employee.name).add_comment("Info", _("Frappe-Konto {0} angelegt (Eintritt).").format(user))


def konto_anlegen(employee, mail: str, profile: list[str]) -> str:
	user = frappe.new_doc("User")
	user.update(
		{
			"email": mail,
			"first_name": employee.first_name,
			"last_name": employee.last_name,
			"enabled": 1,
			"user_type": "System User",
			"send_welcome_email": int(bool(_einstellung("eintritt_willkommensmail", 0))),
		}
	)
	if frappe.db.exists("Module Profile", MODULPROFIL):
		user.module_profile = MODULPROFIL
	user.set("role_profiles", [{"role_profile": p} for p in profile])
	user.insert(ignore_permissions=True)
	# Wie ERPNext beim Verknüpfen: der Mitarbeiter sieht nur den eigenen Datensatz.
	frappe.db.set_value("Employee", employee.name, "user_id", user.name, update_modified=False)
	employee.user_id = user.name
	if employee.get("create_user_permission"):
		add_user_permission("Employee", employee.name, user.name, ignore_permissions=True)
		if employee.company:
			add_user_permission("Company", employee.company, user.name, ignore_permissions=True)
	return user.name


def austritt_pruefen(employee, heute=None, anlegen=True):
	"""Checkliste zum Austrittsdatum und Sperre des Kontos am Stichtag."""
	if not employee.relieving_date:
		return
	liste = checkliste(employee.name, "Austritt")
	if not liste and anlegen:
		liste = checkliste_anlegen(employee, "Austritt")
	elif liste and getdate(liste.stichtag) != getdate(employee.relieving_date) and liste.status == "Offen":
		_stichtag_verschieben(liste, getdate(employee.relieving_date))
	if getdate(heute or today()) >= sperre_ab(employee):
		konto_sperren(employee, liste)


def _stichtag_verschieben(liste, neu):
	versatz = (neu - getdate(liste.stichtag)).days
	liste.stichtag = neu
	for punkt in liste.punkte:
		if not punkt.erledigt and punkt.faellig:
			punkt.faellig = add_days(punkt.faellig, versatz)
	liste.save(ignore_permissions=True)


def konto_sperren(employee, liste=None):
	user = employee.user_id
	if not user or user in ("Administrator", "Guest"):
		if liste:
			_automatisch(liste, erledigt=True, bemerkung=_("Kein Frappe-Konto verknüpft."))
		return
	if frappe.db.get_value("User", user, "enabled"):
		doc = frappe.get_doc("User", user)
		doc.enabled = 0
		doc.save(ignore_permissions=True)
		clear_sessions(user=user, force=True)
		frappe.get_doc("Employee", employee.name).add_comment(
			"Info", _("Frappe-Konto {0} deaktiviert (Austritt zum {1}).").format(user, frappe.format(employee.relieving_date, "Date"))
		)
	if liste:
		_automatisch(liste, erledigt=True, konto=user)


# --- Täglicher Lauf -----------------------------------------------------------------------------


def taeglich(heute=None):
	"""Scheduler: offene Konten zum Eintritt anlegen, Konten zum Austritt sperren."""
	heute = getdate(heute or today())
	offen = frappe.get_all(CHECKLISTE, filters={"art": "Eintritt", "status": "Offen"}, pluck="mitarbeiter")
	for name in offen:
		_einzeln(lambda: eintritt_pruefen(frappe.get_doc("Employee", name), heute), name)
	grenze = add_days(heute, -sperre_nach_tagen())
	austritte = frappe.get_all("Employee", filters={"relieving_date": ("<=", grenze), "user_id": ("is", "set")}, fields=["name", "user_id"])
	for m in austritte:
		if frappe.db.get_value("User", m.user_id, "enabled"):
			_einzeln(lambda: austritt_pruefen(frappe.get_doc("Employee", m.name), heute, anlegen=False), m.name)


def _einzeln(aufgabe, name):
	"""Ein Fehler bei einem Mitarbeiter hält die übrigen nicht auf."""
	frappe.db.savepoint("tc_team")
	try:
		aufgabe()
	except Exception:
		frappe.db.rollback(save_point="tc_team")
		frappe.log_error(title=f"Ein- und Austritt: {name}")
	else:
		if not frappe.in_test:
			frappe.db.commit()
