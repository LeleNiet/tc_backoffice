"""Wiederholbare Einrichtung des Backoffice. Aufruf: bench --site <site> execute tc_backoffice.einrichtung.einrichten

Jeder Schritt prüft, was schon da ist, und legt nur Fehlendes an. Nichts wird überschrieben,
was Menschen im Desk geändert haben dürfen (z. B. Preise).
"""

import frappe

from tc_backoffice.einrichtung import (
	abo,
	bank_belege,
	grunddaten,
	oberflaeche,
	produkt,
	rechnung,
	rechte,
	vertrieb,
)


def einrichten():
	grunddaten.einrichten()
	rechte.einrichten()
	oberflaeche.einrichten()
	vertrieb.einrichten()
	produkt.einrichten()
	bank_belege.einrichten()
	abo.einrichten()
	rechnung.einrichten()
	frappe.db.commit()
