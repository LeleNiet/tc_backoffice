# Image und Aktualisierung

Wie das Backoffice gebaut, aktualisiert und ausgeliefert wird (BO-21). Grundlage: `docs/BACKOFFICE_PLAN.md`, Technik und Betrieb.

## Grundsatz

Alle fremden Apps (Frappe, ERPNext, CRM, Helpdesk, HR und die übrigen) bleiben unverändert und lassen sich jederzeit auf einen neuen Stand ihres Zweigs heben. `tc_backoffice` erweitert nur über Hooks, eigene DocTypes, Custom Fields, Client Scripts, Druckvorlagen und Fixtures. Das prüfen zwei Wächter bei jedem PR:

| Wächter | Prüft |
| --- | --- |
| `scripts/waechter.py` (`make waechter`) | keine ersetzenden Hooks (`override_doctype_class`, `override_whitelisted_methods`, `override_doctype_dashboards`), kein Überschreiben von Attributen fremder Module oder Klassen, keine DocTypes in Fixtures, kein Unterpaket mit dem Namen einer fremden App, kein Ändern fremder Quellen beim Bau |
| `tc_backoffice/betrieb/test_aktualisierbarkeit.py` (in `make test`) | in der Site: keine ersetzenden Hooks, keine Datei unter `www/` oder `templates/`, die eine Datei einer fremden App überdeckt, kein fremder DocType in einem eigenen Modul |

## Images

| Stufe | Bau | Zweck |
| --- | --- | --- |
| `laufzeit` | `make image` | alle Apps aus `deploy/apps.json`; die eigene App wird aus dem Arbeitsordner eingehängt (Entwicklung) |
| `produktion` | `make image-produktion` | dazu `tc_backoffice` auf dem Commit des Repositorys; dieses Image geht auf test-office und office |

Jede App steht in `deploy/apps.json` mit genauem Commit, das Basis-Image `frappe/erpnext` im `deploy/Containerfile` mit Tag und Digest. `app-revisions.json` im Image nennt alle Commits einschließlich `tc_backoffice`. Die Prüfung `verify` baut bei jedem PR beide Stufen, prüft das Produktions-Image auf derselben Site (Tests und Rauchtest) und legt es auf `main` als `ghcr.io/leleniet/tc_backoffice:main` und `:<commit>` ab.

Gleicher Bau, gleiches Image: Auch die Python-Pakete stehen fest, in `deploy/python-pakete.txt` (Vorgabe für pip und uv beim Bau). Sonst zieht ein zweiter Bau ein Paket, das zwischendurch neu erschienen ist. Die Datei schreibt `scripts/python_stand.sh` (`make python-stand IMAGE=…`); angehoben wird sie nur zusammen mit neuen App-Ständen im nächtlichen Lauf (Bau mit `PYTHON_STAND=frei`).

`make fingerabdruck IMAGE=…` bildet eine Prüfsumme über Commits, Python-Pakete, Quellen und gebaute Oberflächen. Zwei Bauten desselben Stands haben denselben Fingerabdruck. Nicht mitgezählt wird, was jeder Bau zufällig anders schreibt: Bytecode, Quellkarten (`*.map` nennen zufällige Bauordner) und der daraus folgende Prüfwert im Dateinamen gebauter Dateien.

## Nächtlicher Lauf

Workflow `naechtlich` jede Nacht um 2:17 Uhr (Winterzeit):

1. `scripts/pin_apps.py` hebt jede App ohne `"fest": true` auf den Stand ihres Zweigs, `--basis` hebt das Basis-Image auf den neuesten Tag `v16.x.y` und übernimmt die Commits von Frappe und ERPNext daraus. Nie angehoben werden die Hauptversion (v17), Raven, Insights und Telephony: das geschieht von Hand. Hat eine dieser festen Apps einen neueren Stand, meldet der Lauf das in Raven (`pin_apps.py --feste-melden`), damit er nicht übersehen wird.
2. Gibt es nichts Neues, endet der Lauf.
3. Sonst wird das neue Produktions-Image gebaut (Python-Pakete frei aufgelöst und danach in `deploy/python-pakete.txt` festgehalten) und mit `scripts/aktualisierungstest.sh` gegen eine Kopie der Site geprüft: Site auf dem alten Image (`:main`) mit Einrichtung und Beispieldaten, Wechsel auf das neue Image, `bench migrate`, alle Tests von `tc_backoffice`, Rauchtest mit Anmeldung, Rechnung und Ticket.
4. Grün: Der neue Stand (`apps.json`, `Containerfile`, `python-pakete.txt`) kommt als PR `nacht/anheben-…` mit Auto-Merge nach `main`. Ein Merge aus der CI startet auf `main` keine Prüfung; der Job `ausliefern` wartet deshalb auf den Merge (höchstens 3 Stunden) und startet `pruefung` auf `main` ausdrücklich. Erst dieser Lauf legt das Image `:main` ab, das die Server nachziehen.
5. Rot: `main` bleibt unverändert, Raven meldet die angehobenen Apps und den roten Schritt.

Mit Daten des Vortags: `make aktualisierungstest ALT=<Image> NEU=<Image> SICHERUNG=<Ordner>` spielt eine Sicherung von test-office (`*-database.sql.gz`, `*-files.tar`, `*-private-files.tar`) auf dem alten Image ein und prüft dann wie oben. Der Lauf auf test-office mit der Sicherung des Vortags gehört zum Server (BO-22).

## Auslieferung und Rücksprung

`scripts/ausrollen.sh <Image>` (`make ausrollen NEU=…`) läuft dort, wo die Site läuft:

1. Wartungsmodus an, Sicherung von Datenbank und Dateien nach `private/vor-ausrollen/<Zeit>` (die letzten drei bleiben, `TC_SICHERUNGEN_BEHALTEN`).
2. Neues Image starten, `bench migrate`, Rauchtest. In der Produktion liest der Rauchtest nur; mit `--schreiben` (Testumgebung) legt er Rechnung und Ticket an und nimmt beides zurück.
3. Wartungsmodus aus, Rauchtest über HTTP, Meldung in Raven.

Bei einem Fehler startet wieder das alte Image. Hat `bench migrate` schon begonnen, wird zusätzlich die Sicherung von unmittelbar davor eingespielt, denn das alte Image kann die umgestellte Datenbank nicht lesen. Danach Rauchtest und Meldung in Raven. `--ruecksprung-ueben` liefert aus und springt danach absichtlich zurück, zum Üben.

Umgebung: `TC_COMPOSE` (Compose-Aufruf des Servers), `TC_SITE`, `TC_DB_ROOT_PASSWORD` aus dem Geheimnisspeicher, `TC_IMAGE_DATEI` (dort steht danach das laufende Image). Für die Anmeldung im HTTP-Rauchtest `TC_RAUCHTEST_BENUTZER` und `TC_RAUCHTEST_PASSWORT`, in der Produktion ein Konto ohne Rechte.

## Meldungen

- In der Site: `tc_backoffice.betrieb.melden.raven` schreibt in den Raven-Kanal aus den TC Einstellungen.
- Aus der CI: `scripts/raven_melden.py` über die REST-Schnittstelle von test-office. Geheimnisse der CI: `TC_RAVEN_URL`, `TC_RAVEN_TOKEN` (`schlüssel:geheimnis` eines Dienstkontos), `TC_RAVEN_KANAL`. Fehlen sie, steht die Meldung nur im Protokoll; GitHub meldet einen roten Lauf zusätzlich per E-Mail.
