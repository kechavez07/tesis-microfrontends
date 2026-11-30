# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; vendor/bin/pint --test
test-unit:        ; php artisan test --testsuite=Unit
migrate:          ; php artisan migrate --force
test-integration: ; php artisan test --testsuite=Integration
test-contract:    ; php artisan test --testsuite=Contract
ci: lint test-unit migrate test-integration test-contract
