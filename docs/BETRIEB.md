# Betriebshandbuch Backoffice

Für Leo und Simon: aufsetzen, sichern, wiederherstellen, überwachen. Das Einspielen neuer Stände steht in `docs/AKTUALISIERUNG.md` (BO-21). Auf den Servern wird nichts von Hand im Desk eingerichtet; alles kommt aus dem Image und aus `tc_backoffice.einrichtung.einrichten`.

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
| `/etc/tc-backoffice/sicherung.env` | `RESTIC_REPOSITORY`, `RESTIC_PASSWORD_FILE`, `TC_RESTIC_ZWEITE`, `TC_RESTIC_ZWEITE_PASSWORT_DATEI`, `TC_SICHERUNG_PUSH_URL`, `TC_SITE`, `TC_COMPOSE` |
| `/etc/tc-backoffice/server.env` | `TC_IMAGE`, `TC_SITE`, `TC_DOMAIN`, `TC_ACME_MAIL`, `TC_ERLAUBTE_NETZE` |

Zusätzlich offline (ausgedruckt im Tresor der Firma): das Passwort beider restic-Ablagen und der `encryption_key` aus `site_config.json`. Ohne den `encryption_key` sind nach einer Wiederherstellung alle in Frappe gespeicherten Passwörter und Schlüssel unlesbar; ohne das restic-Passwort ist die Sicherung wertlos.

Der Schlüssel der Produktion liegt nie auf test-office.

## Erster Start eines Servers

Braucht Simons Ja je Server.

1. Hetzner Cloud: Server (Debian 13, Standort Falkenstein oder Nürnberg), Firewall „tc-office“ (bzw. „tc-test-office“) anlegen und zuweisen:
   - SSH (22) nur von den Adressen von Leo und Simon.
   - 80 und 443: office von überall, test-office nur aus den freigegebenen Netzen.
   - Sonst nichts eingehend. Die Hetzner-Firewall greift vor Docker; Docker umgeht die Firewall des Servers selbst.
2. DNS: A- und AAAA-Eintrag auf den Server.
3. Repository nach `/opt/tc_backoffice` (Deploy-Schlüssel, nur lesen), dann `deploy/server/einrichten.sh office` (bzw. `test`).
4. Geheimnisse und `server.env` füllen (siehe oben), `chmod 600`.
5. Starten und Site anlegen:

   ```bash
   cd /opt/tc_backoffice
   export TC_COMPOSE="docker compose -f deploy/compose.server.yaml --env-file /etc/tc-backoffice/server.env"
   $TC_COMPOSE up -d --wait
   $TC_COMPOSE exec backend bench new-site "$TC_SITE" --mariadb-user-host-login-scope='%' \
     --db-root-username root --db-root-password "$(cat /etc/tc-backoffice/geheimnisse/db_root_passwort)" \
     --install-app erpnext --admin-password "<aus 1Password>"
   # weitere Apps in der Reihenfolge von deploy/apps.json, zuletzt tc_backoffice (wie make site)
   ```

6. Nur test-office: `$TC_COMPOSE exec backend bench --site "$TC_SITE" set-config tc_umgebung test`.
7. `bench migrate`, dann `bench execute tc_backoffice.einrichtung.einrichten`. In den TC Einstellungen Produkt-Adresse eintragen (test-office: `https://test.traeger-complete.de/...`, nie das echte Produkt) und die Push-Adresse von Uptime Kuma.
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
- Zeiten: Datenbank zu jeder vierten Stunde um :15, Dateien 2:30, Prüfung sonntags 5:00.
- Sperre fail2ban: zehn Versuche in zehn Minuten, eine Stunde.
