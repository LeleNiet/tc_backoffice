# SEPA-Lastschrift über Revolut (BO-16)

Gebaut nach der Beschreibung der Merchant API von Revolut. Einen Testzugang für die Lastschrift gibt es
bei Revolut nicht; geprüft ist alles gegen eine Attrappe (`tc_backoffice/test_lastschrift.py`). Der
Schalter „Revolut Lastschrift“ in den TC Einstellungen ist ab Werk aus und setzt „Revolut (Konto und
Belege)“ voraus.

## Ablauf

1. **Link zum Mandat.** Knopf „Lastschrift › Link zum Mandat senden“ am Kunden oder automatisch nach der
   Unterschrift in Documenso (Einstellung „Link zum Mandat nach der Unterschrift senden“). Es entsteht ein
   Eintrag „Angefragt“ im Mandatsverzeichnis (TC Lastschriftmandat). Der Link gilt 30 Tage (Einstellung).
2. **Mandatsseite** `/lastschrift?schluessel=…` im Aufbau von Frappe. Der Kunde öffnet das Fenster von
   Revolut, gibt dort seine IBAN ein und stimmt zu. Die IBAN berührt das Backoffice nie; es kennt nur die
   letzten vier Stellen und den Kontoinhaber.
3. **Erteilt.** Revolut meldet den Beginn der Zahlung. Das System liest den Auftrag nach, hält
   Mandatsreferenz, Kontoinhaber und IBAN-Ende fest und schickt die **Bestätigung** an den Kunden.
4. **Aktiv.** Nach dem Eingang speichert das System das Zahlungsmittel für spätere Einzüge, setzt am
   Kunden Zahlungsweg „Lastschrift“ und die Mandatsreferenz (Zahlungsbedingung „SEPA-Lastschrift“) und
   erstattet den Betrag der Erteilung. Ein älteres aktives Mandat desselben Kunden wird „Ersetzt“.
5. **Ankündigung.** Jede Rechnung mit Lastschrift nennt Betrag, Einzugstag, Mandatsreferenz und
   Gläubiger-ID (BO-06) und ist damit die Ankündigung.
6. **Einzug** (TC Lastschrift, stündlich): am Einzugstag der Rechnung, frühestens zwei Kalendertage nach
   ihrem Versand (TC Rechnungslauf oder versendete Mail an der Rechnung). Eingezogen wird der offene
   Betrag, Cent-genau, je Rechnung genau einmal. Das Mandat muss aktiv sein und dieselbe Referenz tragen
   wie die Rechnung; sonst kein Einzug, Meldung in Raven, die Rechnung wartet auf Überweisung.
7. **Eingang** bucht eine Zahlung (Zahlungsart „SEPA-Lastschrift“) auf das Bankkonto für Einzüge.
   **Fehlschlag** lässt die Rechnung offen, **Rückgabe** (Streitfall bei Revolut) storniert die Zahlung,
   die Rechnung ist wieder offen. Beides meldet Raven. Ein neuer Einzug derselben Rechnung läuft nicht
   automatisch (jede Rückgabe kostet 15 €); der Kunde überweist oder ein Mensch entscheidet.

## Meldungen von Revolut

Adresse: `https://<backoffice>/api/method/tc_backoffice.lastschrift.revolut_meldung`. Zu abonnieren:
`ORDER_PAYMENT_AUTHORISATION_STARTED`, `ORDER_COMPLETED`, `ORDER_PAYMENT_DECLINED`,
`ORDER_PAYMENT_FAILED`, `ORDER_CANCELLED` und die Streitfälle (`DISPUTE_*`).

- Signatur `Revolut-Signature` = `v1=` HMAC SHA-256 über `v1.{Revolut-Request-Timestamp}.{Inhalt}`,
  Zeitstempel (Millisekunden) höchstens fünf Minuten von jetzt. Sonst 401 ohne Eintrag.
- Danach liest das System Auftrag oder Streitfall bei Revolut nach; nur dieser Stand zählt.
- Jede Meldung (Ereignis und Auftrag) wird nur einmal verarbeitet (TC Revolut Meldung). Fehlt eine
  Meldung, liest der stündliche Abgleich offene Stände nach.

## Einrichtung beim Start

- Geheimnisse aus dem Container, nie aus der Datenbank: `TC_REVOLUT_MERCHANT_SCHLUESSEL` (geheimer Schlüssel
  der Merchant API) und `TC_REVOLUT_MELDUNG_GEHEIMNIS` (signing_secret der Meldung), jeweils auch als
  `…_DATEI` oder `tc_…` in site_config.json.
- In den TC Einstellungen (Reiter „Zahlung und Rechnung“): öffentlicher Schlüssel für das Fenster,
  echte Gläubiger-ID, Bankkonto für Einzüge (das Händlerkonto bei Revolut), API-Version.
- Meldung bei Revolut anlegen (`POST /api/webhooks`) mit der Adresse oben.
- Mandatsverzeichnis: aufbewahren bis mindestens 14 Monate nach dem letzten Einzug; vorher lässt sich ein
  Mandat nicht löschen.

## Vorschläge, Bestätigung offen

- Betrag bei Erteilung 1,00 € mit Erstattung: Revolut erteilt das Mandat über eine erste Zahlung
  (Frage 2 im Plan). Lässt Revolut eine Erteilung ohne Zahlung zu, entfällt das.
- Ein Mandat für wechselnde Monatsbeträge (Frage 1 im Plan): gebaut wie von Revolut beschrieben mit
  gespeichertem Zahlungsmittel und Einzug durch uns (`initiator: merchant`).
- Gebühr je Einzug ist eine Schätzung nach Tarif (Einstellungen), nicht die Abrechnung von Revolut;
  sie steht je Einzug in TC Lastschrift. Der Bericht „TC Lastschriftgebuehren“ (Kachel „Lastschriftgebühren“)
  zeigt je Monat Einzüge, eingezogene Summe, Gebühren und Rückgaben (Gebühr je Rückgabe aus den Einstellungen).
- Kein automatischer zweiter Einzug nach Fehlschlag oder Rückgabe.
