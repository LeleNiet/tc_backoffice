# Nummernkreise

Eingerichtet von `tc_backoffice/einrichtung/nummernkreise.py` (Serien, Benennungsregeln) und `tc_backoffice/nummern.py` (Startwerte, endgültige Rechnungsnummer, Kundennummer). Alles über Property Setter, Custom Field und Hooks; ERPNext selbst bleibt unverändert.

## Schema

| Beleg | Nummer | Zähler |
| --- | --- | --- |
| Kunde | KD-##### (Debitorennummer, zufällig 10000–69999) | – |
| Angebot | AN-JJ-###### | je Jahr |
| Auftragsbestätigung | AU-JJ-###### | je Jahr |
| Lieferschein | LF-JJ-###### | je Jahr |
| Rechnung | RE-JJ-###### | je Jahr |
| Rechnungskorrektur | RK-JJ-###### | je Jahr |
| Mahnung | MA-JJ-###### | je Jahr |
| Abo | AB-JJ-###### | je Jahr |
| Ticket | TK-JJ-###### | je Jahr |
| Lastschrift | LS-JJ-###### | je Jahr |
| Vertrag | VTR-###### | fortlaufend |
| Mandat | MAN-###### | fortlaufend |
| Zahlung (intern) | ZE-JJ-###### | je Jahr, ab 1 |
| Deal (intern) | CRM-DEAL-JJ-##### | je Jahr, ab 1 |
| Rechnungsentwurf (vorläufig) | ENTW-##### | fortlaufend |

JJ ist das Jahr des Belegdatums. Beim DATEV-Export steht nur die Zahl der Kundennummer (ohne „KD-“).

## Rechnungen: vorläufige und endgültige Nummer

- Jeder Rechnungsentwurf, auch eine Rechnungskorrektur, heißt zunächst `ENTW-#####`. Entwürfe dürfen gelöscht werden; das verbraucht keine Rechnungsnummer.
- Beim Buchen (Hook `before_submit`) bekommt der Beleg die nächste Nummer `RE-JJ-…` oder `RK-JJ-…` und wird umbenannt. Positionen, Zahlungsplan, Anhänge, Verknüpfungen (Rechnungslauf, Nutzungsmeldung, Lastschrift) und alle Buchungen folgen der neuen Nummer. Am Beleg steht ein Kommentar mit beiden Nummern.
- Erst danach wird die Rechnung verschickt und im Produkt abgelegt. Der Kunde sieht nur die endgültige Nummer.
- Gebuchte Rechnungen werden nie gelöscht, sondern mit einer Rechnungskorrektur ausgeglichen. So bleiben RE und RK lückenlos.
- Eine Korrektur heißt auf dem Beleg „Rechnungskorrektur“, nie „Gutschrift“ (umsatzsteuerlich ist eine Gutschrift die Abrechnung durch den Empfänger).

## Startwerte

- Externe Serien beginnen je Jahr bei einer zufälligen Zahl zwischen 100000 und 500000, interne bei 1.
- Der Planer setzt täglich die Startwerte des laufenden Jahres und ab Dezember auch die des nächsten; eine schon begonnene Serie bleibt unberührt. Vertrag und Mandat bekommen einmalig einen Startwert.
- Jeder gesetzte Startwert steht in der Liste „TC Startwert“ (Serie, Jahr, Startwert, Zeitpunkt). Die Liste ist nur lesbar und nur anhängbar; sie gehört zur Verfahrensdokumentation und erklärt, warum ein Jahr nicht bei 1 beginnt.

## Vorschläge, Bestätigung offen

- Das Schema und der zufällige Jahresbeginn sind mit dem Steuerbüro abzustimmen.
- Debitorenbereich 10000–69999 (Kontenrahmen SKR03/SKR04, Personenkonten fünfstellig).
