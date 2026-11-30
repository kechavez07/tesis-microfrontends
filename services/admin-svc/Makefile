# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; npm run lint
test-unit:        ; npm run test
migrate:          ; npx node-pg-migrate up -m migrations
test-integration: ; npm run test:integration
test-contract:    ; npm run test:pact:provider
ci: lint test-unit migrate test-integration test-contract
