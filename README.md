# Backoffice Träger Complete

Frappe mit ERPNext, CRM, Helpdesk, HR und weiteren Apps der Version 16, erweitert nur über die eigene App `tc_backoffice`. Plan: [`docs/BACKOFFICE_PLAN.md`](docs/BACKOFFICE_PLAN.md), Arbeitspakete: [`docs/pakete/`](docs/pakete/README.md).

## Lokale Umgebung

Voraussetzung: Docker mit Compose v2 und mindestens 8 GB freier Speicher für Images.

```bash
make image     # baut das Image mit allen Apps aus deploy/apps.json (einmalig, rund 15 Minuten)
make site      # startet alles und legt die Site tc.localhost mit allen Apps an
```

Hinter einem TLS-Proxy: `make image CA_BUNDLE=/pfad/zur/ca-kette.pem`. Stände der Apps und Prüfung: [`docs/APPS_PRUEFUNG.md`](docs/APPS_PRUEFUNG.md).

Danach im Browser `http://localhost:8080` öffnen, Anmeldung als `Administrator` mit dem Passwort `admin`. Diese Zugangsdaten gelten nur in der Wegwerf-Umgebung.

| Befehl | Wirkung |
| --- | --- |
| `make up` | Dienste starten |
| `make image` | Image aus `deploy/apps.json` bauen |
| `make apps-check` | prüfen, dass jede App einen festen Commit hat |
| `make site` | Site anlegen, falls sie fehlt, fehlende Apps installieren, migrieren; Entwicklermodus an |
| `make test` | Tests der eigenen App `tc_backoffice` (`MODULE=…` für ein Modul) |
| `make sim-test` | Tests des Produkt-Simulators (ohne Docker) |
| `make status` | Dienste und installierte Apps |
| `make logs` | Protokolle verfolgen |
| `make shell` | Kommandozeile im Backend (`bench …`) |
| `make console` | Python-Konsole der Site |
| `make down` | anhalten, Daten bleiben |
| `make reset` | alles verwerfen: Container, Datenbank, Sites |

Einstellbar über Umgebungsvariablen: `TC_IMAGE` (Image, Standard `tc-backoffice:dev`), `TC_PORT` (Standard 8080), `TC_SITE` (Standard `tc.localhost`), `TC_DB_ROOT_PASSWORD`, `ADMIN_PASSWORD`.

Mehrere Arbeitskopien gleichzeitig: je Kopie einen eigenen Projektnamen und Port wählen, zum Beispiel `COMPOSE_PROJECT_NAME=tc-bo03 TC_PORT=8083 make site`.

Bricht `make site` mittendrin ab, bleibt eine halbe Site zurück. Dann `make reset` und `make site` erneut ausführen.

## Aufbau

| Pfad | Inhalt |
| --- | --- |
| `deploy/compose.dev.yaml` | lokale Umgebung auf Basis von `pwd.yml` aus [frappe_docker](https://github.com/frappe/frappe_docker) |
| `tc_backoffice/` | eigene App: Einstellungen, Meldungen, Einrichtung; lokal in alle Frappe-Container eingehängt |
| `docs/schnittstelle/produkt.openapi.yaml` | Vertrag der Schnittstelle zum Produkt (SV-1) |
| `simulatoren/produkt/` | Simulator des Produkts nach diesem Vertrag, im Compose-Dienst `produkt-sim` (Adresse `http://produkt-sim:8099` im Netz `tc`) |
| `docs/BACKOFFICE_PLAN.md` | fachlicher Plan, Stand 4.12.2026 |
| `docs/pakete/` | eine Auftragsdatei je Arbeitspaket |
