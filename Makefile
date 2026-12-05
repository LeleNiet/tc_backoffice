# Bedienung der lokalen Umgebung. Voraussetzung: Docker mit Compose v2.
SHELL := /bin/bash
COMPOSE := docker compose -f deploy/compose.dev.yaml
# Dieselben Namen liest deploy/compose.dev.yaml; export hält beide gleich.
TC_SITE ?= tc.localhost
TC_DB_ROOT_PASSWORD ?= admin
export TC_SITE TC_DB_ROOT_PASSWORD
SITE := $(TC_SITE)
ADMIN_PASSWORD ?= admin
EXEC := $(COMPOSE) exec -T backend

IMAGE ?= tc-backoffice:dev
APP_ORDER := $(shell python3 -c 'import json; print(" ".join(a["name"] for a in json.load(open("deploy/apps.json"))[1:]))')
# Nur hinter einem TLS-Proxy nötig: Pfad zu einem CA-Bündel, das beim Bauen zusätzlich gilt.
CA_BUNDLE ?=
comma := ,
BUILD_PROXY := $(if $(CA_BUNDLE),--secret id=ca$(comma)src=$(CA_BUNDLE) --network host --build-arg HTTPS_PROXY --build-arg https_proxy)

.PHONY: help up site down reset logs shell console status image apps-check test sim-test server-test

help: ## Diese Übersicht
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-8s %s\n", $$1, $$2}'

up: ## Umgebung starten
	$(COMPOSE) up -d --wait backend websocket queue scheduler frontend produkt-sim

site: up ## Site mit ERPNext anlegen (überspringt, wenn sie besteht)
	@if $(EXEC) test -d sites/$(SITE); then \
		echo "Site $(SITE) besteht bereits."; \
	else \
		$(EXEC) bench new-site $(SITE) --mariadb-user-host-login-scope='%' \
			--db-root-username=root --db-root-password='$(TC_DB_ROOT_PASSWORD)' \
			--admin-password='$(ADMIN_PASSWORD)' --set-default; \
	fi
	@# Apps in der Reihenfolge von deploy/apps.json, zuletzt tc_backoffice; fehlt eine, bricht make site ab.
	$(EXEC) bash -c 'for app in $(APP_ORDER) tc_backoffice; do \
		[ -d apps/$$app ] || { echo "App $$app fehlt im Image $(IMAGE)" >&2; exit 1; }; \
		if ! bench --site $(SITE) list-apps | grep -q "^$$app "; then \
			bench --site $(SITE) install-app $$app || exit 1; fi; done'
	$(EXEC) bench --site $(SITE) migrate
	$(EXEC) bench --site $(SITE) execute tc_backoffice.einrichtung.einrichten
	$(EXEC) bench --site $(SITE) execute frappe.db.set_single_value --args '["TC Einstellungen", "produkt_url", "http://produkt-sim:8099/api/betreiber/v1"]'
	$(EXEC) bench --site $(SITE) set-config developer_mode 1
	$(EXEC) bench --site $(SITE) clear-cache
	@echo "Bereit: http://localhost:$${TC_PORT:-8080} (Administrator / $(ADMIN_PASSWORD))"

down: ## Umgebung anhalten, Daten bleiben
	$(COMPOSE) down

reset: ## Alles verwerfen: Container, Datenbank, Sites
	$(COMPOSE) down --volumes --remove-orphans

logs: ## Protokolle verfolgen
	$(COMPOSE) logs -f --tail=100

shell: ## Kommandozeile im Backend
	$(COMPOSE) exec backend bash

console: ## Python-Konsole der Site
	$(COMPOSE) exec backend bench --site $(SITE) console

test: ## Tests der eigenen App (MODULE=… für ein Modul)
	$(EXEC) bench --site $(SITE) set-config allow_tests 1
	@# Frappe lässt je Stunde nur 60 neue Konten zu; wiederholte Testläufe überschreiten das (nur Test-Site).
	$(EXEC) bench --site $(SITE) set-config -p throttle_user_limit 100000
	$(EXEC) bench --site $(SITE) run-tests --app tc_backoffice $(if $(MODULE),--module $(MODULE),)

sim-test: ## Tests des Produkt-Simulators (ohne Docker)
	python3 -m unittest discover -s simulatoren/produkt -t simulatoren/produkt

server-test: ## Prüfungen der Serverdateien (BO-22, ohne Docker)
	python3 scripts/test_server.py

status: ## Dienste und installierte Apps
	$(COMPOSE) ps
	$(EXEC) bench --site $(SITE) list-apps

image: apps-check ## Image mit allen Apps aus deploy/apps.json bauen (danach TC_IMAGE=tc-backoffice:dev)
	docker build -f deploy/Containerfile $(BUILD_PROXY) -t $(IMAGE) .

apps-check: ## Prüfen, dass jede App einen festen Commit hat
	python3 scripts/pin_apps.py --check
