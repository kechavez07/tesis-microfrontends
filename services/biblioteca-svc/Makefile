# Contrato CI — no cambiar los nombres de los objetivos; el workflow los llama.
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; vendor/bin/pint --test
test-unit:        ; vendor/bin/phpunit --testsuite=Unit
migrate:          ; php artisan migrate --force
test-integration: ; vendor/bin/phpunit --testsuite=Integration
test-contract:    ; vendor/bin/phpunit --testsuite=Contract
ci: lint test-unit migrate test-integration test-contract
