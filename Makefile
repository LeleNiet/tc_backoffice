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

.PHONY: help up site down reset logs shell console status

help: ## Diese Übersicht
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-8s %s\n", $$1, $$2}'

up: ## Umgebung starten
	$(COMPOSE) up -d --wait backend websocket queue scheduler frontend

site: up ## Site mit ERPNext anlegen (überspringt, wenn sie besteht)
	@if $(EXEC) test -d sites/$(SITE); then \
		echo "Site $(SITE) besteht bereits."; \
	else \
		$(EXEC) bench new-site $(SITE) --mariadb-user-host-login-scope='%' \
			--db-root-username=root --db-root-password='$(TC_DB_ROOT_PASSWORD)' \
			--admin-password='$(ADMIN_PASSWORD)' --install-app erpnext --set-default; \
	fi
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

status: ## Dienste und installierte Apps
	$(COMPOSE) ps
	$(EXEC) bench --site $(SITE) list-apps
