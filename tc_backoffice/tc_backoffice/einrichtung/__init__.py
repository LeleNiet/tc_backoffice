"""Wiederholbare Einrichtung des Backoffice. Aufruf: bench --site <site> execute tc_backoffice.einrichtung.einrichten

Jeder Schritt prüft, was schon da ist, und legt nur Fehlendes an. Nichts wird überschrieben,
was Menschen im Desk geändert haben dürfen (z. B. Preise).
"""

import frappe

from tc_backoffice.einrichtung import (
	abo,
	apps,
	abrechnung,
	bank_belege,
	bestand,
	grunddaten,
	lastschrift,
	mahnung,
	navigation,
	nummernkreise,
	oberflaeche,
	plattform,
	produkt,
	rechnung,
	rechte,
	team,
	termine_telefonie,
	vertrag,
	vertrieb,
	wechsel,
)
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import vorgaben_eintragen


def einrichten():
	vorgaben_eintragen()
	grunddaten.einrichten()
	rechte.einrichten()
	oberflaeche.einrichten()
	navigation.einrichten()
	vertrieb.einrichten()
	produkt.einrichten()
	bank_belege.einrichten()
	abo.einrichten()
	wechsel.einrichten()  # braucht die Abo-Felder aus abo
	abrechnung.einrichten()
	rechnung.einrichten()
	team.einrichten()
	termine_telefonie.einrichten()
	vertrag.einrichten()
	lastschrift.einrichten()
	mahnung.einrichten()  # braucht die Firma aus grunddaten
	bestand.einrichten()
	apps.einrichten()  # Grundeinrichtung der übrigen Apps nach dem Plan
	nummernkreise.einrichten()  # nach grunddaten (Firma) und den Custom Fields
	plattform.einrichten()  # nach produkt (Felder am Kunden)
	frappe.db.commit()
