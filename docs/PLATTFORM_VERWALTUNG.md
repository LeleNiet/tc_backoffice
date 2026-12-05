# Verwaltung der Plattform in App Control

Die Seiten des Betreiberbereichs der Plattform stehen 1:1 in App Control (Leiste „Produkt“), mit denselben Namen, derselben Reihenfolge, denselben Unterseiten und demselben Aussehen der Tabellen und Karten. Gelesen wird live aus dem Produkt; das Backoffice speichert nur, was es für Rechnung und Abgleich braucht (`TC Mandantenstatus`).

## Seiten

| Seite | Adresse | Inhalt |
|---|---|---|
| Träger | `/app/tc-traeger` | Kennzahlen als Filter (Träger, In Betrieb, In Einrichtung, Testträger), Tabelle mit Suche „Name oder Kurzname“ und „Nur gesperrte“. „Träger anlegen“ führt ins CRM (Abschluss „Gewonnen“ legt an). |
| Trägerakte | `/app/tc-traeger/<Kundennummer>` | Kopf mit „Bearbeiten“ und Zustand, wartende Anträge, Weg der Einrichtung, Zugang der Geschäftsführung (Mail ansehen, Einladung erneut, Link, Code, Zurücksetzen, Notfallweg), Paket, Stand der Einrichtung, Gesperrte E-Mail-Domains, Verwaltende Person wiederherstellen, Rolle „Geschäftsführung“ ergänzen, Smart, Grunddaten, Einrichtung und Datenübernahme (Bericht als CSV), Zustand des Trägers (Sperren, Entsperren, Freischalten, Zurücksetzen, Löschen). |
| Nutzung | `/app/tc-nutzung` | Summen je Träger ohne Personen. |
| Löschprobelauf | `/app/tc-loeschprobelauf` | Probelauf der Löschfristen, nur lesend. |
| KI | `/app/tc-ki/uebersicht`, `/einstellungen`, `/meldungen`, `/rueckmeldungen` | Übersicht (Anfragen, Kosten, Anteil je Träger, Anfragen pro Tag), Einstellungen (Smart für alle Träger, Modell und Grenzen, Beratung und Aufwand, Schlüssel, Anweisungen mit echtem Text und Fassungen), Meldungen, Rückmeldungen (Filter, Gruppen, „Als Paket ausgeben“, Löschen mit Grund). |
| Betreiberkonten | `/app/tc-betreiber` | Konten des Betreibers, Deaktivieren; das Konto des Backoffice und das letzte aktive Konto nicht. |

## Zwei Personen

Zurücksetzen des Zugangs, Notfallweg, Einrichtung zurücksetzen und Löschen brauchen zwei Personen, wie in der Plattform. Person A beantragt (`POST /mandanten/{kn}/antraege`), die angefragte zweite Person bestätigt oder lehnt ab, erst dann führt das Produkt aus. Das Produkt hält die Anträge; das Backoffice zeigt sie in der Akte und benachrichtigt die zweite Person. Jede schreibende Anfrage trägt den Kopf `X-Betreiber` (angemeldete Person) und, wo nötig, `Idempotency-Key`. Beantragen und bestätigen dürfen nur System Manager und TC Technik; die zweite Person muss eine andere aktive Person mit einer dieser Rollen sein. Löschen und Zurücksetzen verlangen den Kurznamen als Bestätigung, der Notfallweg den schriftlichen Antrag als PDF und den Abgleich im Register.

## Rechte

Lesen: System Manager, TC Technik, TC Onboarding Support, TC Geschäftsführung; die Trägerliste zusätzlich Vertrieb und Buchhaltung. Pflegen und Handeln: System Manager und TC Technik. Der Server prüft jede Handlung.

## Noch nicht übernommen

Support-Einblick in einen Träger, Sperre der Einrichtung aufheben, Übergabe-Datei, Testträger anlegen, Glocke mit Hinweisen, einladbare Konten mit Vorschau je Konto, Paket zuweisen und widerrufen, Plattform-Einstellungen `recovery_confirm_hours` und `auditor.*`. Die Produkt-Seite (Betreiber-API) fehlt noch ganz; bis dahin läuft alles gegen den Simulator.
