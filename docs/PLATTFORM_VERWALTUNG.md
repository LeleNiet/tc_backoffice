# Steuerung der Plattform in App Control

App Control steuert nur das Produkt. Was Frappe schon kann, regelt Frappe: Betreiberkonten sind Frappe-Nutzer mit Rollen und Zwei-Faktor-Anmeldung, Träger entstehen über das CRM (Abschluss „Gewonnen“) und stehen als Kunde im ERP, Preise und Preisänderungen im ERP („Verträge und Abrechnung“). Jede Funktion der alten Seiten Pakete, Nutzung, Was ist neu?, Geplante Aktualisierung und KI muss hier vorhanden sein; das Aussehen folgt Frappe. Gelesen wird live aus dem Produkt; das Backoffice speichert nur, was es für Rechnung und Abgleich braucht (`TC Mandantenstatus`).

## Leiste

| Eintrag | Adresse | Inhalt |
|---|---|---|
| Übersicht | `/app/traeger-complete` | Startseite mit den Gruppen Produkt und Technik. |
| Pakete | `/app/tc-pakete` | Basic, Premium, Ultra nebeneinander; Grund- und Zusatzfunktionen je Paket. |
| Nutzung | `/app/tc-nutzung` | Summen je Träger ohne Personen; ein Klick öffnet den Kunden im ERP. |
| Was ist neu? (Pflege) | `/app/tc-neuigkeit` | Neuigkeiten für alle Träger. |
| Geplante Aktualisierung | `/app/tc-aktualisierung` | Wartungsfenster ankündigen. |
| KI | `/app/tc-ki/uebersicht`, `/einstellungen`, `/meldungen`, `/rueckmeldungen` | Übersicht (Anfragen, Kosten, Anteil als Balken je Träger, Anfragen pro Tag), Einstellungen (Smart für alle Träger, Modell und Grenzen, Beratung und Aufwand, Schlüssel, Anweisungen an Smart mit Fassungen), Meldungen zum Abarbeiten, Rückmeldungen (Suche, Filter, Gruppen, „Als Paket ausgeben“ als Markdown, Löschen nach Bestätigung). |
| Plattform-Einstellungen | `/app/tc-plattform-einstellungen` | Paketwechsel ab, gesperrte E-Mail-Domains, Wetter. |
| Technik | | Aufträge ans Produkt, Schnittstellenprotokoll, Tagesstand, Einstellungen. |

## Was ist neu? (Pflege)

Wie in der Plattform: Entwurf → Veröffentlichen → Zurückziehen → Wieder zum Entwurf; bearbeitet wird nur der Entwurf, gelöscht nur ein Entwurf, der noch nicht im Produkt ist. Jeder Übergang fragt mit genannter Folge nach („„Titel“ erscheint sofort bei allen Trägern …“) und trägt den gelesenen Stand; hat jemand inzwischen geändert, lehnt der Server ab und die Maske lädt neu. Art (Neu, Verbessert, Behoben) muss gewählt werden; Titel einzeilig bis 120, Text bis 4000 Zeichen, ohne E-Mail-Adressen, Steuer- und Formatzeichen. „Nur bei Funktion“ kommt aus dem Produkt; ist die Liste nicht lesbar, sagt die Maske, dass neue Einträge für alle Träger gelten. Bei einem Konflikt beim Speichern behält Frappe die Eingaben im Formular (in der Plattform: „Ihre Eingaben sind erhalten“).

## Geplante Aktualisierung

Es gibt immer nur eine Ankündigung. „Ankündigen“ zeigt vorher, wie es die Träger sehen, und fragt „Bestehende Ankündigung ersetzen?“, wenn schon eine angekündigt ist; „Zurücknehmen“ nimmt den Hinweis bei allen Trägern weg. Zustände: Entwurf, Angekündigt, Zurückgenommen, Ersetzt. Zusatz für die Träger mit Vorgabe „Speichern Sie vorher Ihre Arbeit.“, höchstens 200 Zeichen ohne E-Mail-Adresse, Telefonnummer und Steuerzeichen. Das Fenster dauert höchstens 24 echte Stunden; Uhrzeiten, die es wegen der Zeitumstellung nicht oder doppelt gibt, lehnt der Server ab. Der Vorlauf der Ankündigung ist eine eigene Plattform-Einstellung (`platform.maintenance_lead_hours`, 1 bis 168 Stunden, Vorschlag 24); er steht über der Liste mit „Bearbeiten“ und in den Plattform-Einstellungen.

## KI

Wie in der Plattform (`texte-ki.ts`, `KiEinstellungen.tsx`, `KiTechnik.tsx`, `KiRueckmeldungen.tsx`):

- Speichern geht als Auftrag ans Produkt; die Seite wartet auf die Antwort und meldet erst dann „gespeichert“. Lehnt das Produkt ab, steht sein Grund im Fenster (feste Texte je Fehlercode, `plattform.KI_FEHLERTEXTE`); hat jemand inzwischen geändert, zeigt die Seite den neuen Stand („Jemand hat die Einstellung inzwischen geändert …“).
- Wechselt das Standardmodell, nennt das Produkt Richtung und Faktor der Kosten; der Hinweis steht bis zum nächsten Speichern in „Modell und Grenzen“. Wechsel von AWS Bedrock zur Claude-API warnt vor der Region außerhalb der EU.
- „Beratung und Aufwand“: Warnung, wenn die Auswahl teurer ist als gespeichert; Hinweis, wenn die Beratung mit Anbieter und Modell nicht wirkt; Aufwand „Hoch“ nur, wenn er schon gilt.
- Schlüssel: „Neuen Schlüssel eintragen“ und „Verbindung testen“ (nur mit hinterlegtem Schlüssel) je Zeile.
- Anweisungen: Der gewählte Bericht des Prüfstands wird sofort vom Produkt bewertet (Hinweis mit Zahl der Fälle, Tabelle Prüfung, Ergebnis, Ziel, Stand). Veröffentlichen geht erst mit bestandenem Lauf und geändertem Text. Gespeichert und gesendet werden nur die Zahlen des Berichts, nie Inhalte. Rückfall mit „Auf frühere Fassung zurückgehen“.
- Rückmeldungen: Kennzeichen „Dringend laut Meldung“ und „Unklar“; im Fenster alle Angaben einschließlich Fehlercodes und Werkzeuge; Zustand nur mit den Wechseln der Plattform, „Eintrag in „Was ist neu?““ nur bei Erledigt (Auswahl aus „Was ist neu?“, „Kein Eintrag“), Priorität 1 bis 3, Bereich, Umfang; Löschen nach „Die Rückmeldung wird endgültig gelöscht. Im Protokoll bleiben nur Art und Zustand.“

## Leiste nach jeder Aktualisierung

`bench migrate` liest eine Leiste nur ein, wenn der Zeitstempel der Datei neuer ist als der Eintrag in der Datenbank. `einrichtung/navigation.leisten_einlesen` (Hook `after_migrate`) vergleicht deshalb jede eigene Leiste und den Workspace mit der Datei und liest bei einer Abweichung neu ein. Die Kurzbefehle des Workspace entsprechen der Leiste, damit auch der Ersatz, den Frappe ohne Leiste baut, dieselben Einträge zeigt.

## Rechte

Lesen: System Manager, TC Technik, TC Onboarding Support, TC Geschäftsführung. Pflegen und Handeln: System Manager und TC Technik. Der Server prüft jede Handlung. Jede schreibende Anfrage an die KI-Seiten des Produkts trägt den Kopf `X-Betreiber` mit der E-Mail der angemeldeten Person, nur für das Protokoll des Produkts.

## Nicht mehr in App Control

Trägerakte (Zugang zurücksetzen, Notfallweg, Sperren, Löschen), Löschprobelauf und Betreiberkonten. Diese Handgriffe bleiben vorerst in der Verwaltung der Plattform selbst.
