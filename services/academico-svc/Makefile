# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; ./mvnw -q spotless:check
test-unit:        ; ./mvnw -q test
# Same code path as the academico-migrate container (R13).
migrate:          ; ./mvnw -q spring-boot:run -Dspring-boot.run.profiles=migrate
test-integration: ; ./mvnw -q verify -Pintegration
# sin pruebas de contrato hasta #96
test-contract:    ; @true
ci: lint test-unit migrate test-integration test-contract
