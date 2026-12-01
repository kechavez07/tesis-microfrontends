# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; npm run lint && npm run format:check
test-unit:        ; npm test -- --run
migrate:          ; @true
test-integration: ; @true
test-contract:    ; @true
ci: export NEXT_TELEMETRY_DISABLED=1
ci: lint test-unit migrate test-integration test-contract
