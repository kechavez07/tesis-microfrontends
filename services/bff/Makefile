# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; npm run lint
test-unit:        ; npm run test
migrate:          ; @true
test-integration: ; npm run test:integration
test-contract:    ; npm run test:pact   # genera contracts/pact/bff-*.json
ci: lint test-unit migrate test-integration test-contract
