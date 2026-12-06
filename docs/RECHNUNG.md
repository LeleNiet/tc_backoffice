# Rechnung, Zahlungsweg und E-Rechnung

Erzeugt, geprüft und eingelesen werden XRechnung und ZUGFeRD von der App European e-Invoice
(`eu_einvoice`). Die eigene App ergänzt nur Felder, Einrichtung, Druckvorlage und den öffentlichen
Hook `after_einvoice_generation`. Rechnungsnummern, vorläufige Entwurfsnummer und Startwerte: `docs/NUMMERNKREISE.md`.

## Am Kunden

| Feld | Reiter | Wirkung |
| --- | --- | --- |
| Rechnungsformat | E-Rechnung | XRechnung (Standard) oder ZUGFeRD. Setzt das Profil der E-Rechnung (`XRECHNUNG` bzw. `EN 16931`). |
| Leitweg-ID | E-Rechnung | Nur öffentliche Träger, mit Prüfziffer. Ist sie leer, ist die Debitorennummer die Käuferreferenz. |
| Zahlungsweg | Träger Complete | Überweisung (Standard) oder Lastschrift (Feld aus BO-08). Setzt die Zahlungsbedingung „Überweisung“ bzw. „SEPA-Lastschrift“. |
| Mandatsreferenz, IBAN des Mandats | Träger Complete | Mandatsreferenz setzt das Mandatsverzeichnis (BO-16, `docs/LASTSCHRIFT.md`), sobald das Mandat aktiv ist. Ohne Mandatsreferenz wird überwiesen. Die volle IBAN kennt nur Revolut. |

Profil und Käuferreferenz der App `eu_einvoice` sind am Kunden schreibgeschützt; sie folgen diesen Feldern.

## Auf der Rechnung (Druckvorlage „TC Rechnung“)

- Überweisung: Betrag, Fälligkeit, Bankverbindung und GiroCode (EPC069-12, Version 002) mit
  Empfänger, IBAN, Betrag und Rechnungsnummer.
- Lastschrift: kein GiroCode, stattdessen Betrag, Einzugstag, Mandatsreferenz und Gläubiger-ID.
  Damit gilt die Rechnung als Ankündigung. Einzugstag = Rechnungsdatum + „Einzug nach
  Rechnungsdatum“ (Vorschlag 5 Tage, mindestens 2).
- Gutschrift: kein GiroCode, Hinweis auf Verrechnung oder Erstattung.
- Freigabe „Gutschrift ab Schwelle“: Eine Rechnungskorrektur ab dem Nettobetrag aus den TC Einstellungen (500 €, bestätigt am 5.12.2026, 0 schaltet ab) bucht nur die Geschäftsführung, und zwar eine andere Person als die, die sie angelegt hat (`gutschrift.py`). Im Monatslauf wird sie zur Ausnahme und wartet auf die Freigabe.
- Datenübernahme: Mit „Gewonnen“ und Haken „Datenübernahme aus AZAV Pilot“ entsteht einmal je Kunde ein Rechnungsentwurf über den Artikel zum Listenpreis, ohne Nachlass und außerhalb des Monatslaufs (`abo.datenuebernahme_berechnen`). Die Buchhaltung prüft und bucht.

Die E-Rechnung trägt bei Überweisung Zahlungsart 58 mit IBAN und die Rechnungsnummer als
Verwendungszweck, bei Lastschrift Zahlungsart 59 mit Mandatsreferenz, Gläubiger-ID und IBAN des
Mandats.

## Einstellungen (TC Einstellungen, Reiter „Zahlung und Rechnung“)

IBAN, BIC und Gläubiger-ID sind Platzhalter bis zur Firmengründung. Beim Speichern werden IBAN und
Gläubiger-ID geprüft und die Bankverbindung in das Bankkonto „Geschäftskonto“ der Firma übernommen,
aus dem die E-Rechnung die IBAN liest.

Die Einrichtung stellt in den E-Invoice-Einstellungen beim ersten Lauf ein: Fehler der Formatprüfung
als Warnung beim Speichern und Buchen, XRechnung-XML beim Buchen an die Rechnung hängen. Das Feld
„E Invoice Is Correct“ an der Rechnung zeigt das Ergebnis der Formatprüfung.

Damit eine XRechnung die Prüfung besteht, braucht die Firma eine Anschrift (als Firmenanschrift
markiert), eine USt-IdNr. oder Steuernummer und auf der Rechnung einen Ansprechpartner der Firma mit
Telefon und E-Mail; der Kunde braucht eine Rechnungsanschrift mit E-Mail-Adresse (elektronische Adresse des
Käufers). Beides entsteht mit „Gewonnen“ aus der Anschrift am Deal; die E-Mail-Adresse ist die des Trägers, sonst die der
unterzeichnenden Person.

## Eingangsrechnungen

Im Desk unter **E Invoice Import** die XML-Datei (XRechnung) oder das PDF (ZUGFeRD) hochladen. Die
App liest alle Felder aus und prüft das Format. Daraus entsteht die Eingangsrechnung als Entwurf, die
ein Mensch bucht.
