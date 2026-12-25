"""The routes of `contracts/openapi/auth-svc.yaml`, read from the contract itself.

Only the set of operations is checked, not requests or responses (that is not Pact verification).
"""

from pathlib import Path

import yaml
from support import FakeRepository

from app.main import create_app

CONTRACT_PATH = "contracts/openapi/auth-svc.yaml"
METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}


def _contract() -> dict:
    """In the image CI mounts `/contracts`; in a checkout it is at the repository root.

    A missing contract is an error, never a skip.
    """
    for base in Path(__file__).resolve().parents:
        if (path := base / CONTRACT_PATH).is_file():
            return yaml.safe_load(path.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"{CONTRACT_PATH}: mount the repository contracts at /contracts")


CONTRACT = _contract()


def test_ses_012_the_application_serves_exactly_the_operations_of_the_contract():
    """[SES-012] No operation is missing and none is undocumented."""
    app = create_app(repository=FakeRepository(), key_resolver={}.get)
    # `openapi()` still builds the schema in memory; it is only the public URL that is off (R15).
    served = app.openapi()["paths"]
    operations = {(path, method) for path, item in served.items() for method in item}
    declared = {
        (path, method)
        for path, item in CONTRACT["paths"].items()
        for method in item
        if method in METHODS
    }

    missing = sorted(declared - operations)
    undocumented = sorted(operations - declared - {("/health", "get")})

    assert (missing, undocumented) == ([], [])
