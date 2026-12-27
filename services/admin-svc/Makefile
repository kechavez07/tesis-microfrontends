# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; npm run lint
test-unit:        ; npm run test
migrate:          ; npm run migrate   # compila y ejecuta dist/migrate.js, como admin-migrate
test-integration: ; npm run test:integration
test-contract:    ; @true   # sin pruebas de contrato hasta #99
ci: lint test-unit migrate test-integration test-contract
