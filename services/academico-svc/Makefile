# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; ./mvnw -q spotless:check
test-unit:        ; ./mvnw -q test
migrate:          ; ./mvnw -q flyway:migrate
test-integration: ; ./mvnw -q verify -Pintegration
test-contract:    ; ./mvnw -q verify -Ppact-provider
ci: lint test-unit migrate test-integration test-contract
