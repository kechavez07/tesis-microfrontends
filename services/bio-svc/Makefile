# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; ruff check . && ruff format --check .
test-unit:        ; pytest tests/unit
migrate:          ; alembic upgrade head
test-integration: ; pytest tests/integration
test-contract:    ; pytest tests/contract
ci: lint test-unit migrate test-integration test-contract
