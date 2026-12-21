# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci

# The code only reads DB_PASSWORD_FILE (R12). CI still passes DB_PASSWORD, so it is written to a
# temporary file here. Remove this once CI provides the file.
WITH_SECRET = if [ -z "$$DB_PASSWORD_FILE" ] && [ -n "$$DB_PASSWORD" ]; then \
	f=$$(mktemp) && trap 'rm -f "$$f"' EXIT && printf '%s' "$$DB_PASSWORD" > "$$f" \
	&& export DB_PASSWORD_FILE="$$f" || exit 1; fi;

lint:             ; ./mvnw -q spotless:check
test-unit:        ; ./mvnw -q test
# Same code path as the academico-migrate container (R13).
migrate:          ; @$(WITH_SECRET) ./mvnw -q spring-boot:run -Dspring-boot.run.profiles=migrate
test-integration: ; @$(WITH_SECRET) ./mvnw -q verify -Pintegration
# sin pruebas de contrato hasta #96
test-contract:    ; @true
ci: lint test-unit migrate test-integration test-contract
