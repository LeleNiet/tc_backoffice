# Verwaltung der Plattform in App Control

Die Seiten des Betreiberbereichs der Plattform stehen 1:1 in App Control (Leiste „Produkt“), mit denselben Namen, derselben Reihenfolge, denselben Unterseiten und demselben Aussehen der Tabellen und Karten. Gelesen wird live aus dem Produkt; das Backoffice speichert nur, was es für Rechnung und Abgleich braucht (`TC Mandantenstatus`).

## Seiten

| Seite | Adresse | Inhalt |
|---|---|---|
| Träger | `/app/tc-traeger` | Kennzahlen als Filter (Träger, In Betrieb, In Einrichtung, Testträger), Tabelle mit Suche „Name oder Kurzname“ und „Nur gesperrte“. „Träger anlegen“ in fünf Schritten wie in der Plattform (Träger, Anschrift, Rechtliches, Paket und Weg, verwaltende Person). Direkt angelegt werden Testträger (Kundennummer `TEST-<kurzname>`, Einladung nur erfasst); bei „Echter Träger“ führt das Fenster ins CRM, weil Kunde, Abo und Rechnung mit „Gewonnen“ entstehen. |
| Trägerakte | `/app/tc-traeger/<Kundennummer>` | Kopf mit „Bearbeiten“ und Zustand, wartende Anträge, Weg der Einrichtung, Zugang der Geschäftsführung (Mail ansehen, Einladung erneut, Link, Code, Zurücksetzen, Notfallweg), Paket, Stand der Einrichtung, Gesperrte E-Mail-Domains, Verwaltende Person wiederherstellen, Rolle „Geschäftsführung“ ergänzen, Smart, Grunddaten, Einrichtung und Datenübernahme (Bericht als CSV), Zustand des Trägers (Sperren, Entsperren, Freischalten, Zurücksetzen, Löschen). |
| Nutzung | `/app/tc-nutzung` | Summen je Träger ohne Personen. |
| Löschprobelauf | `/app/tc-loeschprobelauf` | Probelauf der Löschfristen, nur lesend. |
| KI | `/app/tc-ki/uebersicht`, `/einstellungen`, `/meldungen`, `/rueckmeldungen` | Übersicht (Anfragen, Kosten, Anteil je Träger, Anfragen pro Tag), Einstellungen (Smart für alle Träger, Modell und Grenzen, Beratung und Aufwand, Schlüssel, Anweisungen mit echtem Text und Fassungen), Meldungen, Rückmeldungen (Filter, Gruppen, „Als Paket ausgeben“, Löschen mit Grund). |
| Betreiberkonten | `/app/tc-betreiber` | Konten des Betreibers, Deaktivieren; das Konto des Backoffice und das letzte aktive Konto nicht. |

## Paket wechseln

Fenster wie in der Plattform: „Neues Paket“, „Gilt ab“ und „Danach ausgeblendet“ (Zusatzfunktionen aus „TC Pakete“, die das neue Paket nicht hat). Den Tag legt die Regel des Vertrags fest (größeres Paket ab heute, kleineres frühestens einen Monat nach Eingang ab dem 16. oder 1., mit Laufzeitende danach); die Vorschau rechnet dieselbe Regel (`traeger.wechsel_ab`). Träger mit Kunde wechseln über das Abo, Testträger direkt im Produkt.

## Träger löschen und Übergabe der Daten

Fenster wie in der Plattform: Prüfpunkte (Testträger oder echter Träger, Aufbewahrungsfrist, Übergabe der Daten mit „Übergabe erfassen“), „Was gelöscht wird“, Haken „verstanden“, Kurzname, dann „Letzte Bestätigung“ mit 5 Sekunden Wartezeit. Die Übergabe (Gesamtexport oder Verzicht, Tag bis heute, Nachweis als PDF wahlweise) ist ein Prüfpunkt, kein Sperrgrund. Ausgeführt wird erst mit der zweiten Person (siehe unten).

## Glocke

Über die Glocke von Frappe (`glocke.py`), Inhalt wie `GET /plattform/hinweise`: „…: Bestätigung von … für „Träger“ angefragt“ an die angefragte zweite Person, Ziel Trägerakte, bis zur Entscheidung ungelesen; eingetragene Aktualisierung an alle mit Leserecht, ohne Punkt an der Glocke, beim Absagen entfernt.

## Zwei Personen

Zurücksetzen des Zugangs, Notfallweg, Einrichtung zurücksetzen und Löschen brauchen zwei Personen, wie in der Plattform. Person A beantragt (`POST /mandanten/{kn}/antraege`), die angefragte zweite Person bestätigt oder lehnt ab, erst dann führt das Produkt aus. Das Produkt hält die Anträge; das Backoffice zeigt sie in der Akte und benachrichtigt die zweite Person. Jede schreibende Anfrage trägt den Kopf `X-Betreiber` (angemeldete Person) und, wo nötig, `Idempotency-Key`. Beantragen und bestätigen dürfen nur System Manager und TC Technik; die zweite Person muss eine andere aktive Person mit einer dieser Rollen sein. Löschen und Zurücksetzen verlangen den Kurznamen als Bestätigung, der Notfallweg den schriftlichen Antrag als PDF und den Abgleich im Register.

## Rechte

Lesen: System Manager, TC Technik, TC Onboarding Support, TC Geschäftsführung; die Trägerliste zusätzlich Vertrieb und Buchhaltung. Pflegen und Handeln: System Manager und TC Technik. Der Server prüft jede Handlung.

## Noch nicht übernommen

- Support-Einblick: Die Plattform hat dafür keine Seite, nur Schnittstellen (`/plattform/mandanten/:id/support/rollen|standorte|funktionen`, nur mit Freigabe des Trägers). Deshalb hier ebenfalls keine Seite.
- Sperre der Einrichtung aufheben, einladbare Konten mit Vorschau je Konto, Plattform-Einstellungen `recovery_confirm_hours` und `auditor.*`.
- Abweichungen der Anträge vom Original (Abgleich durch „Anbindung“, Auftrag P-12): In der Plattform schließt beim Notfallweg die antragstellende Person nach der Bestätigung selbst ab (Frist `recovery_confirm_hours`); hier führt die Bestätigung aus. Die Plattform setzt ein bestimmtes Konto zurück (Vorschlag: `konto_id` im Antrag). Beim Bestätigen verlangt die Plattform Passwort und Code der zweiten Person (Vorschlag: frische Anmeldung im Backoffice, Entscheidung offen). Die Produkt-Seite (Betreiber-API) fehlt noch ganz; bis dahin läuft alles gegen den Simulator.
