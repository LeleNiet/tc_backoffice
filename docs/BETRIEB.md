# Betriebshandbuch Backoffice

Für Leo und Simon: aufsetzen, sichern, wiederherstellen, überwachen. Wie ein neuer Stand entsteht und ausgeliefert wird, steht in `docs/AKTUALISIERUNG.md` (BO-21); wie die Server ihn nachts holen, unten unter „Nächtliche Aktualisierung“. Auf den Servern wird nichts von Hand im Desk eingerichtet; alles kommt aus dem Image und aus `tc_backoffice.einrichtung.einrichten`.

## Übersicht

| Server | Zweck | Erreichbar |
| --- | --- | --- |
| office.traeger-complete.de | Produktion | aus dem Netz, HTTPS |
| test-office.traeger-complete.de | Testumgebung, nur bei Bedarf an | nur aus freigegebenen Netzen (`TC_ERLAUBTE_NETZE`), rotes Band „TEST“ |
| Überwachungsserver (anderer Hetzner-Standort) | Uptime Kuma, zweite Kopie der Sicherung | Uptime Kuma per HTTPS mit Anmeldung, rest-server nur vom Backoffice-Server |

Dateien im Repository:

| Datei | Inhalt |
| --- | --- |
| `deploy/compose.server.yaml` | Dienste auf office und test-office: Frappe aus dem geprüften Image, MariaDB, Redis, Caddy |
| `deploy/server/Caddyfile` | TLS, HSTS, `noindex`, `robots.txt`, IP-Freigabe, Zugriffsprotokoll als JSON |
| `deploy/server/fail2ban/` | Sperre nach zehn gescheiterten Anmeldungen in zehn Minuten, SSH, Wiederholungstäter |
| `deploy/server/einrichten.sh` | Grundeinrichtung eines frischen Servers (Debian 13) |
| `deploy/sicherung/` | Sicherung, Wiederherstellung, Zeitplan (systemd) |
| `deploy/ueberwachung/` | Überwachungsserver: Uptime Kuma, rest-server, Aufräumen der zweiten Kopie |

## Geheimnisse

Alle Geheimnisse liegen in 1Password (Tresor „Backoffice“) und auf dem Server als Dateien, nie im Repository und nie in der Sicherung der Dateien:

| Datei auf dem Server | Inhalt |
| --- | --- |
| `/etc/tc-backoffice/geheimnisse/db_root_passwort` | Root-Passwort von MariaDB |
| `/etc/tc-backoffice/geheimnisse/produkt_schluessel` | Schlüssel des Dienstkontos im Produkt (test-office: Schlüssel der Testinstanz) |
| `/etc/tc-backoffice/geheimnisse/documenso_schluessel`, `documenso_geheimnis` | Documenso |
| `/etc/tc-backoffice/geheimnisse/sipgate_geheimnis`, `graph_geheimnis` | sipgate, Microsoft Graph |
| `/etc/tc-backoffice/geheimnisse/anthropic_schluessel` | Claude API (nur test-office, nur Testdaten; Produktion mit EU-Anbieter) |
| `/etc/tc-backoffice/sicherung.env` | `RESTIC_REPOSITORY`, `RESTIC_PASSWORD_FILE`, `TC_RESTIC_ZWEITE`, `TC_RESTIC_ZWEITE_PASSWORT_DATEI`, `TC_SICHERUNG_PUSH_URL`, `TC_SITE`, `TC_COMPOSE` |
| `/etc/tc-backoffice/server.env` | `TC_SITE`, `TC_DOMAIN`, `TC_WEITERE_ADRESSEN` (frei lassbar, z. B. Übergangsadresse `<ip-mit-strichen>.sslip.io`), `TC_ACME_MAIL`, `TC_ERLAUBTE_NETZE`, `TC_IMAGE_DATEI=/etc/tc-backoffice/image.env`, `TC_RAUCHTEST_BENUTZER`, `TC_RAUCHTEST_PASSWORT` (Produktion: Konto ohne Rechte) |
| `/etc/tc-backoffice/image.env` | `TC_IMAGE=ghcr.io/leleniet/tc_backoffice@sha256:…`, das laufende Image; schreibt `scripts/ausrollen.sh` |

Zusätzlich offline (ausgedruckt im Tresor der Firma): das Passwort beider restic-Ablagen und der `encryption_key` aus `site_config.json`. Ohne den `encryption_key` sind nach einer Wiederherstellung alle in Frappe gespeicherten Passwörter und Schlüssel unlesbar; ohne das restic-Passwort ist die Sicherung wertlos.

Der Schlüssel der Produktion liegt nie auf test-office.

## Erster Start eines Servers

Braucht Simons Ja je Server.

1. Hetzner Cloud: Server (Debian 13, Standort Falkenstein oder Nürnberg), Firewall „tc-office“ (bzw. „tc-test-office“) anlegen und zuweisen:
   - SSH (22) nur von den Adressen von Leo und Simon.
   - 80 und 443: office von überall, test-office nur aus den freigegebenen Netzen.
   - Sonst nichts eingehend. Die Hetzner-Firewall greift vor Docker; Docker umgeht die Firewall des Servers selbst.
2. DNS: A- und AAAA-Eintrag auf den Server, dazu `www.<Name>` (leitet auf den Namen ohne www).
3. Repository nach `/opt/tc_backoffice` (Deploy-Schlüssel, nur lesen), dann `deploy/server/einrichten.sh office` (bzw. `test`).
4. Geheimnisse und `server.env` füllen (siehe oben), `chmod 600`.
5. Starten und Site anlegen:

   ```bash
   cd /opt/tc_backoffice
   echo "TC_IMAGE=$(docker image inspect -f '{{index .RepoDigests 0}}' "$(docker pull -q ghcr.io/leleniet/tc_backoffice:main)")" > /etc/tc-backoffice/image.env
   export TC_COMPOSE="docker compose -f deploy/compose.server.yaml --env-file /etc/tc-backoffice/server.env --env-file /etc/tc-backoffice/image.env"
   $TC_COMPOSE up -d --wait
   $TC_COMPOSE exec backend bench new-site "$TC_SITE" --mariadb-user-host-login-scope='%' \
     --db-root-username root --db-root-password "$(cat /etc/tc-backoffice/geheimnisse/db_root_passwort)" \
     --install-app erpnext --admin-password "<aus 1Password>"
   # weitere Apps in der Reihenfolge von deploy/apps.json, zuletzt tc_backoffice (wie make site)
   ```

6. Nur test-office: `$TC_COMPOSE exec backend bench --site "$TC_SITE" set-config tc_umgebung test`.
7. `bench migrate`, dann das Nur-Lese-Konto der Auswertungen: `bench execute tc_backoffice.einrichtung.apps.insights_konto --kwargs "{\"root_passwort\": \"$(cat /etc/tc-backoffice/geheimnisse/db_root_passwort)\"}"` (auch nach jeder Wiederherstellung, Datenbankkonten sind nicht in der Sicherung), dann `bench execute tc_backoffice.einrichtung.einrichten`. In den TC Einstellungen Produkt-Adresse eintragen (test-office: `https://test.traeger-complete.de/...`, nie das echte Produkt) und die Push-Adresse von Uptime Kuma.
8. Zwei-Faktor für alle Konten: System Settings, „Enable Two Factor Auth“.
9. Erste Sicherung von Hand: `systemctl start tc-sicherung@dateien.service`, dann Wiederherstellung üben (unten).

## Sicherung

`deploy/sicherung/sicherung.sh`, gestartet von systemd:

| Zeitplan | Art | Inhalt |
| --- | --- | --- |
| alle vier Stunden (0:15, 4:15, …) | `db` | Datenbank und `site_config` |
| täglich 2:30 | `dateien` | Datenbank, öffentliche und private Dateien |
| sonntags 5:00 | `pruefen` | Aufräumen (Tagesstände 30 Tage, Monatsstände 12 Monate) und `restic check` |

Ablauf: `bench backup` in den Arbeitsordner des Containers (nicht unter `private/backups`, sonst gerät die Sicherung in die nächste Sicherung), auf den Server kopieren, `restic backup` in die erste Ablage, `restic copy` in die zweite, Meldung an Uptime Kuma. Scheitert ein Schritt, meldet das Skript „down“; bleibt die Meldung aus, schlägt Uptime Kuma Alarm.

- **Erste Ablage:** eigenes Unterkonto der vorhandenen Storage Box des Produkts, `RESTIC_REPOSITORY=sftp:<unterkonto>@<box>.your-storagebox.de:office`, Zugang per SSH-Schlüssel von root.
- **Zweite Ablage:** rest-server auf dem Überwachungsserver mit `--append-only`. Der Backoffice-Server kann dort nur neue Stände ablegen, nichts löschen; ein Angreifer auf dem Backoffice-Server erreicht diese Kopie also nicht. Aufgeräumt wird auf dem Überwachungsserver mit `deploy/ueberwachung/aufraeumen.sh`.

Stand ansehen: `restic snapshots --host <site>`. Eine Sicherung von Hand: `systemctl start tc-sicherung@db.service`, Protokoll mit `journalctl -u tc-sicherung@db`.

## Wiederherstellung

`deploy/sicherung/wiederherstellen.sh [<Stand>] [<Ziel-Site>]`

- Üben, ohne die laufende Site anzufassen: `wiederherstellen.sh latest probe.<domain>` legt eine zweite Site an, spielt Datenbank und Dateien ein und übernimmt den `encryption_key`. Danach prüfen (unten) und die Probe entfernen: `bench drop-site probe.<domain> --no-backup`.
- Ernstfall auf demselben Server: Wartungsmodus an, `wiederherstellen.sh <Stand>` (Ziel ist `TC_SITE`), Rauchtest, Wartungsmodus aus, Eintrag unten.
- Ernstfall auf neuem Server: „Erster Start“ Schritte 1 bis 4, Dienste starten, ohne Site anzulegen, dann `wiederherstellen.sh latest` (legt die Site aus dem Abzug an). Danach DNS umstellen.

Prüfen nach jeder Wiederherstellung: Anmeldung, Zahl der Rechnungen, Kunden und Abos wie vorher, eine private Datei öffnen, ein gespeichertes Passwort lesbar (etwa das E-Mail-Konto).

Vierteljährlich üben und unten festhalten.

### Übungsprotokoll

| Datum | Wo | Stand | Ergebnis |
| --- | --- | --- | --- |
| 5.12.2026, 5:00 | Entwicklungsumgebung (Cloud), restic 0.16 mit lokaler erster Ablage und rest-server 0.14 im Nur-Anhängen-Modus als zweiter | `dateien` von 4:59, 4,7 MiB | Wiederhergestellt in eine neue Site in 39 Sekunden. Probenotiz und private Probedatei, die nach der Sicherung gelöscht wurden, waren wieder da; 4 Rechnungen, 53 Kunden, 18 Abos, 26 Produktaufträge wie in der Quelle; `encryption_key` gleich. Löschen in der zweiten Ablage vom Backoffice aus wurde abgelehnt. |

Die erste Übung auf test-office folgt, sobald der Server steht.

## Nächtliche Aktualisierung

Die CI baut nachts einen neuen Stand, prüft ihn gegen eine Kopie der Site und legt ihn nach grünem Lauf als `ghcr.io/leleniet/tc_backoffice:main` ab (BO-21). Die Server holen ihn selbst; die CI braucht keinen Zugang zu den Servern.

- `deploy/server/nachziehen.sh`, Timer `tc-nachziehen.timer` um 3:30, nach der Sicherung von 2:30.
- **test-office** liefert den neuesten Stand von `:main` aus: `scripts/ausrollen.sh <Image@sha256> --schreiben` (Sicherung, migrate, Rauchtest mit Anlegen und Zurücknehmen, bei Fehler zurück auf das alte Image und die Sicherung, Meldung in Raven).
- **office** merkt einen neuen Stand vor und liefert ihn erst aus, wenn er seit 20 Stunden unverändert auf `:main` liegt (`TC_WARTEZEIT_STUNDEN`), test-office ihn also eine Nacht lang hatte. Der Rauchtest liest nur, damit keine Rechnungsnummer verbraucht wird.
- Beide Server liefern immer mit Prüfsumme aus (`…@sha256:…`), fahren also genau dasselbe Image.
- **Sperre:** Solange `/etc/tc-backoffice/ausrollen-gesperrt` besteht, liefert der Server nichts aus; in die Datei gehört der Grund. Nach einer roten Meldung von test-office legt sie, wer die Meldung liest, auf office an (`echo "<Grund>" > /etc/tc-backoffice/ausrollen-gesperrt`) und löscht sie nach der Klärung.
- Aktualisierungstest mit den Daten des Vortags: `make aktualisierungstest ALT=<läuft> NEU=<neu> SICHERUNG=<Ordner>`; den Ordner füllt `restic restore latest --tag dateien --target <Ordner>`.
- Sicherungen vor dem Ausrollen liegen unter `sites/<site>/private/vor-ausrollen/` (die letzten drei) und sind damit in der täglichen Sicherung der Dateien enthalten.

## Bestandsträger übernehmen

Beim Umschalten werden die Träger, die es im Produkt schon gibt, als Kunde mit Abo angelegt (BO-23, `tc_backoffice/bestand.py`). Der Abgleich hat für jeden Mandanten schon einen „TC Mandantenstatus“ angelegt; offen ist ein Mandant, solange er keinen Kunden hat.

1. Liste „TC Mandantenstatus“, Knopf „Bestandsträger übernehmen“ (nur Geschäftsführung), Laufzeit und Vertragsbeginn wählen (leer: nächster Monatserster). Einzeln geht es im Formular mit „Träger Complete“ > „Als Kunde übernehmen“.
2. Je Mandant entsteht ein Kunde mit Name, Kurzname und Mandanten-ID aus dem Produkt, Debitorennummer = Kundennummer, Zahlungsweg Überweisung, Rechnung zentral, dazu das Haupt-Abo mit dem Paket aus dem Produkt. Ein Auftrag „Mandant anlegen“ entsteht nicht; der Mandant besteht schon.
3. Nicht übernommen und mit Grund gemeldet: Testmandanten und Kundennummern außerhalb des Debitorenbereichs (TC Einstellungen, „Erste Debitorennummer“ bis 69999). Diese klärt die Geschäftsführung mit dem Produkt; danach den Knopf noch einmal drücken. Ein zweiter Lauf legt nichts doppelt an.
4. Danach je Kunde nachtragen, was das Produkt nicht kennt: Rechnungsanschrift, Ansprechpartner, bei Lastschrift das Mandat.

## Monatsprobelauf

Vor der Produktion läuft auf test-office ein ganzer Monat mit Testdaten, damit in der Produktion keine Testrechnung die Nummernkreise belegt. Nur auf test-office, nur mit der Testinstanz des Produkts.

| Schritt | Was | Erwartet |
| --- | --- | --- |
| 1 | Zwei Test-Deals bis „Gewonnen“, Vertrag über Documenso unterschreiben | Kunde, Haupt-Abo, Auftrag „Mandant anlegen“ erledigt |
| 2 | Im Produkt (Testinstanz) UE erfassen, ein Standort mit eigenem Abo | Abgleich zeigt Einrichtungsstand und Zahlen |
| 3 | Paketwechsel mitten im Monat, Kündigung zum 15. bei einem dritten Kunden | Paketstände am Abo, Laufzeitende im Produkt |
| 4 | Am 2. Werktag des Folgemonats: Monatslauf | Nutzungsmeldungen, Rechnungen geprüft und gebucht, versendet (nur an Testadressen), im Produkt abgelegt |
| 5 | Eine Rechnung bezahlen (Bankumsatz der Attrappe), eine offen lassen | Zahlung zugeordnet; offene Rechnung: Erinnerung, 1. und 2. Mahnung nach den Fristen (Datum vorstellen) |
| 6 | Vorschlag „nur lesen“ freigeben, danach zahlen | Mandant „nur lesen“, nach der Zahlung wieder aktiv |

Danach in der Konsole: `bench --site <site> execute tc_backoffice.probelauf.bericht --kwargs '{"monat": "JJJJ-MM"}'`. Der Bericht zählt Verträge, Mandanten, Meldungen, Rechnungen, Zahlungen, Mahnungen und Nur-Lese-Schritte und listet jede Ausnahme im Rechnungslauf, jeden fehlgeschlagenen Produktauftrag und jeden Eintrag im Fehlerprotokoll. Abgenommen ist der Probelauf, wenn `ohne_handarbeit` wahr ist. Ergebnis unten festhalten.

| Monat | Umgebung | Ergebnis |
| --- | --- | --- |
| | | (folgt auf test-office) |

## Beispieldaten (nur test-office)

Zum Durchklicken füllt `bench --site <site> execute tc_backoffice.beispieldaten.anlegen` die Test-Site mit erfundenen Daten: Mitarbeitende mit Rollen, Ein- und Austrittslisten, Tageszettel, Leads und Deals in allen Stufen, Kunden mit Abo (Basic, Premium, Ultra), Rechnungen, eine Gutschrift, Zahlungen, Mahnungen, Kontobewegungen, Tickets, „Was ist neu“, eine geplante Aktualisierung und einen Kurs.

- Läuft nur mit `"tc_umgebung": "test"` in der site_config.json, sonst bricht es ab. Vorher eine Sicherung anlegen.
- Wiederholbar: Ein zweiter Lauf legt nichts doppelt an.
- Alle Adressen enden auf `traeger-beispiel.example` (reserviert, nie zustellbar). E-Mails sind im Lauf stumm; die Schalter `versand_aktiv`, `mahnung_versenden`, `lohnbericht_aktiv` und `eintritt_willkommensmail` schaltet der Lauf aus.
- Aufträge an das Produkt aus dem Lauf werden abgebrochen, weil test-office kein Produkt angebunden hat.

## Überwachung

Uptime Kuma auf dem Überwachungsserver (`deploy/ueberwachung/compose.yaml`). Monitore:

| Monitor | Art | Alarm |
| --- | --- | --- |
| office erreichbar | HTTP(S) auf `/api/method/ping`, jede Minute | nach drei Fehlschlägen |
| Zertifikat office | Ablauf in weniger als 14 Tagen | einmal täglich |
| Abgleich mit dem Produkt | Push; die App meldet sich nach jedem Abgleich (alle fünf Minuten, `meldungen.herzschlag`) | nach 15 Minuten Stille |
| Sicherung Datenbank | Push aus `sicherung.sh db` | nach fünf Stunden Stille |
| Sicherung Dateien | Push aus `sicherung.sh dateien` | nach 25 Stunden Stille |
| test-office | wie office, nur wenn hochgefahren (pausiert sonst) | |

Alarmwege: Raven (über den Webhook der App) und zusätzlich E-Mail und Mitteilung aufs Handy an Leo und Simon direkt aus Uptime Kuma. Raven läuft auf dem Server, den es überwacht, und fällt mit ihm aus; deshalb der zweite Weg.

## Absicherung

- HTTPS mit HSTS (ein Jahr), `X-Robots-Tag: noindex`, `robots.txt` verbietet alles.
- Hetzner-Firewall (siehe „Erster Start“), SSH nur mit Schlüssel.
- Ratenbegrenzung der Anmeldung in Frappe; fail2ban sperrt nach zehn gescheiterten Anmeldungen in zehn Minuten für eine Stunde (Kette `DOCKER-USER`), Wiederholungstäter eine Woche. Gesperrte Adressen: `fail2ban-client status tc-anmeldung`.
- Zwei-Faktor oder Passkey für alle Konten.
- Automatische Sicherheitsupdates des Betriebssystems (`unattended-upgrades`).

## Vorschläge, Bestätigung offen

- Überwachungsserver mit rest-server als zweiter, vom Backoffice-Server nicht löschbarer Kopie (statt einer zweiten Storage Box, die kein Nur-Anhängen kennt).
- Zeiten: Datenbank zu jeder vierten Stunde um :15, Dateien 2:30, Nachziehen 3:30, Prüfung sonntags 5:00.
- office wartet 20 Stunden statt auf eine ausdrückliche Meldung von test-office. Eine rote Nacht auf test-office hält office nur über die Sperrdatei an. Eine automatische Sperre bräuchte einen Weg von test-office zu office (etwa ein eigenes Kennzeichen im Registry); das ist offen.
- Sperre fail2ban: zehn Versuche in zehn Minuten, eine Stunde.
