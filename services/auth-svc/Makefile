# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci

# El código solo lee DB_PASSWORD_FILE (R12). El CI aún entrega DB_PASSWORD: aquí pasa a un
# fichero temporal. Se quita cuando el CI entregue el fichero.
CON_SECRETO = if [ -z "$$DB_PASSWORD_FILE" ] && [ -n "$$DB_PASSWORD" ]; then \
	f=$$(mktemp) && trap 'rm -f "$$f"' EXIT && printf '%s' "$$DB_PASSWORD" > "$$f" \
	&& export DB_PASSWORD_FILE="$$f" || exit 1; fi;

lint:             ; ruff check . && ruff format --check .
test-unit:        ; pytest tests/unit
migrate:          ; @$(CON_SECRETO) alembic upgrade head
test-integration: ; @$(CON_SECRETO) pytest tests/integration
test-contract:    ; pytest tests/contract # operaciones de auth-svc.yaml; falta verificar el Pact del bff
ci: lint test-unit migrate test-integration test-contract
