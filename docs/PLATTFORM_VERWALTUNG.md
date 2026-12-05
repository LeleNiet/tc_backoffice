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
| KI | `/app/tc-ki/uebersicht`, `/einstellungen`, `/meldungen`, `/rueckmeldungen` | Übersicht (Anfragen, Kosten, Anteil als Balken je Träger, Anfragen pro Tag), Einstellungen (Smart für alle Träger, Modell und Grenzen, Beratung und Aufwand, Schlüssel, Anweisungen an Smart mit Fassungen), Meldungen zum Abarbeiten, Rückmeldungen (Filter, Gruppen, „Als Paket ausgeben“, Löschen mit Grund). |
| Plattform-Einstellungen | `/app/tc-plattform-einstellungen` | Paketwechsel ab, gesperrte E-Mail-Domains, Wetter. |
| Technik | | Aufträge ans Produkt, Schnittstellenprotokoll, Tagesstand, Einstellungen. |

## Leiste nach jeder Aktualisierung

`bench migrate` liest eine Leiste nur ein, wenn der Zeitstempel der Datei neuer ist als der Eintrag in der Datenbank. `einrichtung/navigation.leisten_einlesen` (Hook `after_migrate`) vergleicht deshalb jede eigene Leiste und den Workspace mit der Datei und liest bei einer Abweichung neu ein. Die Kurzbefehle des Workspace entsprechen der Leiste, damit auch der Ersatz, den Frappe ohne Leiste baut, dieselben Einträge zeigt.

## Rechte

Lesen: System Manager, TC Technik, TC Onboarding Support, TC Geschäftsführung. Pflegen und Handeln: System Manager und TC Technik. Der Server prüft jede Handlung. Jede schreibende Anfrage an die KI-Seiten des Produkts trägt den Kopf `X-Betreiber` mit der E-Mail der angemeldeten Person, nur für das Protokoll des Produkts.

## Nicht mehr in App Control

Trägerakte (Zugang zurücksetzen, Notfallweg, Sperren, Löschen), Löschprobelauf und Betreiberkonten. Diese Handgriffe bleiben vorerst in der Verwaltung der Plattform selbst.
