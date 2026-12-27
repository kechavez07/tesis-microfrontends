# Contrato común: cada app/servicio expone los mismos objetivos en su propio Makefile.
# Uso: make ci SERVICE=services/bff   |   make up   |   make e2e   |   make down
# make up exige exportar antes el umbral facial (ADR-0013); sin él bio-svc no arranca (fallo cerrado, sin default):
#   export BIO_UMBRAL_TAU=<valor>
# make up y make e2e publican solo en 127.0.0.1 (usan docker-compose.ci.yml, #373).
# Mediciones de la tesis: make up-eval (mismo requisito) y make down-eval.
SERVICE ?=
export SECRETS_DIR ?= $(CURDIR)/.secrets
export REGISTRY ?= local
export TAG ?= ci
COMPOSE = docker compose -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.ci.yml

.PHONY: ci image secretos up down up-eval down-eval e2e
ci:       ; $(MAKE) -C $(SERVICE) ci
image:    ; docker build --target runtime -t local/$(notdir $(SERVICE)):dev $(SERVICE)
secretos: ; bash infra/secrets/generar.sh $(SECRETS_DIR)
up: secretos
	$(COMPOSE) -f infra/compose/docker-compose.dev.yml build
	$(COMPOSE) -f infra/compose/docker-compose.dev.yml up -d --wait auth-db bio-db admin-db academico-db biblioteca-db
	for m in auth bio admin academico biblioteca; do $(COMPOSE) --profile migrate run --rm $$m-migrate; done
	$(COMPOSE) -f infra/compose/docker-compose.dev.yml up -d --wait
down:     ; $(COMPOSE) -f infra/compose/docker-compose.dev.yml down -v
# Entorno de evaluación (ADR-0014): imágenes runtime, sin dev.yml ni ci.yml. down-eval conserva los datos.
COMPOSE_EVAL = docker compose -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.eval.yml
up-eval: secretos
	@test -n "$$BIO_UMBRAL_TAU" || { echo "up-eval: exporta BIO_UMBRAL_TAU (valor calibrado)" >&2; exit 1; }
	$(COMPOSE_EVAL) build
	$(COMPOSE_EVAL) up -d --wait auth-db bio-db admin-db academico-db biblioteca-db
	for m in auth bio admin academico biblioteca; do $(COMPOSE_EVAL) --profile migrate run --rm $$m-migrate || exit 1; done
	$(COMPOSE_EVAL) up -d --wait
	$(COMPOSE_EVAL) exec -T bio-svc test ! -e app/fakes
	$(COMPOSE_EVAL) exec -T auth-svc python -m app.seed_users
	$(COMPOSE_EVAL) exec -T auth-svc python -m app.crear_admin --email admin@universidad.test
down-eval: ; $(COMPOSE_EVAL) down
e2e: up
	cd tests/acceptance && BASE_URL=https://localhost npx playwright test
