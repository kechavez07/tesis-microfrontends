# Same target names as every app and service (CI contract).
.PHONY: lint test-unit migrate test-integration test-contract ci
lint:             ; npm run lint
test-unit:        ; npm test
migrate:          ; @true
test-integration: ; @true
test-contract:    ; @true
ci: lint test-unit migrate test-integration test-contract
