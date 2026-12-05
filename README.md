# Backoffice Träger Complete

Frappe mit ERPNext, CRM, Helpdesk, HR und weiteren Apps der Version 16, erweitert nur über die eigene App `tc_backoffice`. Plan: [`docs/BACKOFFICE_PLAN.md`](docs/BACKOFFICE_PLAN.md), Arbeitspakete: [`docs/pakete/`](docs/pakete/README.md).

## Lokale Umgebung

Voraussetzung: Docker mit Compose v2 und mindestens 8 GB freier Speicher für Images.

```bash
make site      # startet alles und legt die Site tc.localhost mit ERPNext an
```

Danach im Browser `http://localhost:8080` öffnen, Anmeldung als `Administrator` mit dem Passwort `admin`. Diese Zugangsdaten gelten nur in der Wegwerf-Umgebung.

| Befehl | Wirkung |
| --- | --- |
| `make up` | Dienste starten |
| `make site` | Site anlegen, falls sie fehlt; Entwicklermodus an |
| `make status` | Dienste und installierte Apps |
| `make logs` | Protokolle verfolgen |
| `make shell` | Kommandozeile im Backend (`bench …`) |
| `make console` | Python-Konsole der Site |
| `make down` | anhalten, Daten bleiben |
| `make reset` | alles verwerfen: Container, Datenbank, Sites |

Einstellbar über Umgebungsvariablen: `TC_IMAGE` (Image, Standard `frappe/erpnext:v16.62.0`), `TC_PORT` (Standard 8080), `TC_SITE` (Standard `tc.localhost`), `TC_DB_ROOT_PASSWORD`, `ADMIN_PASSWORD`.

Mehrere Arbeitskopien gleichzeitig: je Kopie einen eigenen Projektnamen und Port wählen, zum Beispiel `COMPOSE_PROJECT_NAME=tc-bo03 TC_PORT=8083 make site`.

Bricht `make site` mittendrin ab, bleibt eine halbe Site zurück. Dann `make reset` und `make site` erneut ausführen.

## Aufbau

| Pfad | Inhalt |
| --- | --- |
| `deploy/compose.dev.yaml` | lokale Umgebung auf Basis von `pwd.yml` aus [frappe_docker](https://github.com/frappe/frappe_docker) |
| `docs/BACKOFFICE_PLAN.md` | fachlicher Plan, Stand 4.12.2026 |
| `docs/pakete/` | eine Auftragsdatei je Arbeitspaket |
