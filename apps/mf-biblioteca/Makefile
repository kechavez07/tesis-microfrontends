# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; npx ng lint && npm run format:check
test-unit:        ; npx ng test --no-watch   # Vitest + jsdom (por defecto desde Angular 21): sin navegador en la imagen
migrate:          ; @true
test-integration: ; @true
test-contract:    ; @true
ci: lint test-unit migrate test-integration test-contract
