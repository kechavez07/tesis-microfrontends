# Contrato común: cada app/servicio expone los mismos objetivos en su propio Makefile.
# Uso: make ci SERVICE=services/bff   |   make up   |   make e2e   |   make down
# make up exige exportar antes el umbral facial (ADR-0013); sin él bio-svc no arranca (fallo cerrado, sin default):
#   export BIO_UMBRAL_TAU=<valor>
SERVICE ?=
export SECRETS_DIR ?= $(CURDIR)/.secrets
export REGISTRY ?= local
export TAG ?= ci
COMPOSE = docker compose -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.ci.yml

.PHONY: ci image secretos up down e2e
ci:       ; $(MAKE) -C $(SERVICE) ci
image:    ; docker build --target runtime -t local/$(notdir $(SERVICE)):dev $(SERVICE)
secretos: ; bash infra/secrets/generar.sh $(SECRETS_DIR)
up: secretos
	$(COMPOSE) -f infra/compose/docker-compose.dev.yml build
	$(COMPOSE) -f infra/compose/docker-compose.dev.yml up -d --wait auth-db bio-db admin-db academico-db biblioteca-db
	for m in auth bio admin academico biblioteca; do $(COMPOSE) --profile migrate run --rm $$m-migrate; done
	$(COMPOSE) -f infra/compose/docker-compose.dev.yml up -d --wait
down:     ; $(COMPOSE) -f infra/compose/docker-compose.dev.yml down -v
e2e: up
	cd tests/acceptance && BASE_URL=https://localhost npx playwright test
