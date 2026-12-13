"""`/admin/usuarios*` contra una auth-db efímera (contracts/openapi/auth-svc.yaml, ADR-0020)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from support import KID, ec_key, internal_token

from app.main import create_app
from app.passwords import PasswordVerifier

USER_FIELDS = {"id", "email", "nombre_completo", "rol", "estado", "creado_en"}


@pytest.fixture
def signing_key():
    return ec_key()


@pytest.fixture
def client(repository, signing_key):
    return TestClient(
        create_app(
            repository=repository,
            key_resolver={KID: signing_key.public_key()}.get,
            verifier=PasswordVerifier(),
            assertion_key=ec_key(),
        )
    )


@pytest.fixture
def admin_id():
    return uuid.uuid4()


@pytest.fixture
def auth(signing_key, admin_id):
    def headers(**claims):
        values = {
            "sub": str(admin_id),
            "roles": ["ADMIN"],
            "amr": ["pwd", "otp"],
            "act": {"sub": "admin-svc"},
        }
        values.update(claims)
        values = {name: value for name, value in values.items() if value is not None}
        return {
            "Authorization": f"Bearer {internal_token(signing_key, **values)}",
            "X-Request-Id": str(uuid.uuid4()),
        }

    return headers


def new_user(role="ESTUDIANTE", **fields):
    body = {
        "email": f"{uuid.uuid4()}@universidad.test",
        "nombre_completo": "Persona Nueva",
        "rol": role,
    }
    return body | fields


def rows(engine, query, **params):
    with engine.connect() as connection:
        return connection.execute(text(query), params).all()


def scalar(engine, query, **params):
    return rows(engine, query, **params)[0][0]


def database_dump(engine):
    tables = rows(engine, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    return "\n".join(
        str(row[0])
        for (table,) in tables
        for row in rows(engine, f'SELECT t::text FROM "{table}" AS t')
    )


def open_session(repository, user_id):
    return repository.create_session(uuid.UUID(user_id), "PENDIENTE_TOTP", "203.0.113.7")


def session_row(engine, session_id):
    return rows(
        engine,
        "SELECT estado, motivo_revocacion, revocada_en FROM sesion WHERE id = :id",
        id=session_id,
    )[0]


def audit_count(engine, user_id):
    return scalar(
        engine, "SELECT count(*) FROM auditoria WHERE recurso = :r", r=f"usuario/{user_id}"
    )


def test_adm_003_adm_008_creates_user_with_one_time_temporary_password(
    client, auth, engine, admin_id, signing_key, capsys
):
    """[ADM-003] [ADM-008] Rol, cambio obligatorio y hash Argon2id; la clave nunca se guarda."""
    body = new_user("DOCENTE")
    capsys.readouterr()

    response = client.post("/admin/usuarios", json=body, headers=auth())

    assert response.status_code == 201
    payload = response.json()
    assert set(payload) == {"usuario", "password_temporal"}
    user, password = payload["usuario"], payload["password_temporal"]
    assert set(user) == USER_FIELDS
    assert (user["email"], user["rol"], user["estado"]) == (body["email"], "DOCENTE", "ACTIVO")
    assert 12 <= len(password) <= 256

    ((stored_hash, must_change),) = rows(
        engine,
        "SELECT hash, debe_cambiar FROM credencial_password WHERE usuario_id = :id",
        id=user["id"],
    )
    assert stored_hash.startswith("$argon2id$")
    assert must_change is True
    assert PasswordVerifier().verify(stored_hash, password)
    assert rows(
        engine,
        "SELECT actor_id, resultado FROM auditoria WHERE recurso = :r",
        r=f"usuario/{user['id']}",
    ) == [(admin_id, "OK")]

    login = client.post(
        "/password",
        json={"email": body["email"], "password": password, "ip": "203.0.113.7"},
        headers={"Authorization": f"Bearer {internal_token(signing_key)}"},
    )
    assert login.json()["siguiente_factor"] == "CAMBIO_PASSWORD"

    assert password not in capsys.readouterr().out
    assert password not in database_dump(engine)


def test_adm_008_each_user_gets_a_different_temporary_password(client, auth):
    """[ADM-008] Una contraseña constante cumpliría la longitud; debe ser aleatoria."""
    passwords = {
        client.post("/admin/usuarios", json=new_user(), headers=auth()).json()["password_temporal"]
        for _ in range(3)
    }

    assert len(passwords) == 3


def test_adm_004_duplicate_email_ignoring_case_creates_nothing(client, auth, engine):
    """[ADM-004] 409 `email_en_uso`."""
    body = new_user()
    assert client.post("/admin/usuarios", json=body, headers=auth()).status_code == 201
    before = scalar(engine, "SELECT count(*) FROM usuario")

    response = client.post(
        "/admin/usuarios", json=body | {"email": body["email"].upper()}, headers=auth()
    )

    assert response.status_code == 409
    assert response.json() == {"error": "email_en_uso"}
    assert scalar(engine, "SELECT count(*) FROM usuario") == before


@pytest.mark.parametrize(
    "fields",
    [
        {"email": "sin-arroba"},
        {"nombre_completo": ""},
        {"nombre_completo": "x" * 151},
        {"rol": "BIBLIOTECARIO"},
        {"password": "elegida-por-el-cliente"},
    ],
    ids=["email", "empty-name", "long-name", "unknown-role", "extra-field"],
)
def test_adm_004_invalid_data_creates_nothing(client, auth, engine, fields):
    """[ADM-004] 400 generic (R14)."""
    before = scalar(engine, "SELECT count(*) FROM usuario")

    response = client.post("/admin/usuarios", json=new_user() | fields, headers=auth())

    assert response.status_code == 400
    assert response.json() == {"error": "solicitud_invalida"}
    assert scalar(engine, "SELECT count(*) FROM usuario") == before


def test_adm_001_lists_users_by_email_without_secrets(client, auth, engine):
    """[ADM-001] Ordenados por correo y solo con los campos del contrato."""
    suffix = uuid.uuid4().hex
    emails = [f"b-{suffix}@universidad.test", f"a-{suffix}@universidad.test"]
    for email in emails:
        client.post("/admin/usuarios", json=new_user(email=email), headers=auth())

    response = client.get("/admin/usuarios?limite=100", headers=auth())

    assert response.status_code == 200
    payload = response.json()
    listed = [user["email"] for user in payload["elementos"]]
    assert [email for email in listed if suffix in email] == sorted(emails)
    assert all(set(user) == USER_FIELDS for user in payload["elementos"])
    assert payload["total"] == scalar(engine, "SELECT count(*) FROM usuario_rol")

    page = client.get("/admin/usuarios?limite=1&desplazamiento=1", headers=auth()).json()
    assert [user["email"] for user in page["elementos"]] == listed[1:2]
    assert page["total"] == payload["total"]

    for query in ("limite=0", "limite=101", "desplazamiento=-1"):
        rejected = client.get(f"/admin/usuarios?{query}", headers=auth())
        assert (rejected.status_code, rejected.json()) == (400, {"error": "solicitud_invalida"})


def test_adm_001_offset_beyond_the_database_range_is_an_empty_page(client, auth):
    """[ADM-001] El contrato no fija máximo: un desplazamiento enorme no es un 500."""
    response = client.get(f"/admin/usuarios?desplazamiento={2**64}", headers=auth())

    assert response.status_code == 200
    assert response.json()["elementos"] == []


def test_adm_005_role_change_revokes_the_user_sessions_only(client, auth, engine, repository):
    """[ADM-005] El mismo rol no cambia nada; uno nuevo revoca las sesiones abiertas."""
    user_id = client.post("/admin/usuarios", json=new_user(), headers=auth()).json()["usuario"][
        "id"
    ]
    other_id = client.post("/admin/usuarios", json=new_user(), headers=auth()).json()["usuario"][
        "id"
    ]
    session, other = open_session(repository, user_id), open_session(repository, other_id)
    url = f"/admin/usuarios/{user_id}/rol"
    audits = audit_count(engine, user_id)

    unchanged = client.put(url, json={"rol": "ESTUDIANTE"}, headers=auth())

    assert unchanged.json()["rol_cambiado"] is False
    assert session_row(engine, session).estado == "PENDIENTE_TOTP"
    assert audit_count(engine, user_id) == audits

    changed = client.put(url, json={"rol": "DOCENTE"}, headers=auth())

    assert changed.status_code == 200
    assert changed.json()["rol_cambiado"] is True
    assert changed.json()["usuario"]["rol"] == "DOCENTE"
    assert repository.roles(uuid.UUID(user_id)) == ["DOCENTE"]
    revoked = session_row(engine, session)
    assert (revoked.estado, revoked.motivo_revocacion) == ("REVOCADA", "ROL_CAMBIADO")
    assert revoked.revocada_en is not None
    assert session_row(engine, other).estado == "PENDIENTE_TOTP"
    assert audit_count(engine, user_id) == audits + 1


def test_adm_006_adm_007_deactivation_is_idempotent_and_blocks_login(
    client, auth, engine, repository, signing_key
):
    """[ADM-006] [ADM-007] SUSPENDIDO, sesiones revocadas, 401 genérico y una sola auditoría."""
    body = new_user("DOCENTE")
    created = client.post("/admin/usuarios", json=body, headers=auth()).json()
    user_id, password = created["usuario"]["id"], created["password_temporal"]
    session = open_session(repository, user_id)
    url = f"/admin/usuarios/{user_id}/desactivacion"
    audits = audit_count(engine, user_id)

    first = client.post(url, headers=auth())
    revoked_at = session_row(engine, session).revocada_en
    second = client.post(url, headers=auth())

    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json()["estado"] == second.json()["estado"] == "SUSPENDIDO"
    revoked = session_row(engine, session)
    assert (revoked.estado, revoked.motivo_revocacion) == ("REVOCADA", "DESACTIVACION")
    assert revoked.revocada_en == revoked_at
    assert audit_count(engine, user_id) == audits + 1

    login = client.post(
        "/password",
        json={"email": body["email"], "password": password, "ip": "203.0.113.7"},
        headers={"Authorization": f"Bearer {internal_token(signing_key)}"},
    )
    assert (login.status_code, login.json()) == (401, {"error": "credenciales_invalidas"})


@pytest.mark.parametrize("path", ["rol", "desactivacion"])
def test_adm_004_unknown_user_is_not_found(client, auth, path):
    """[ADM-004] Solo un administrador sabe que un usuario no existe."""
    url = f"/admin/usuarios/{uuid.uuid4()}/{path}"

    if path == "rol":
        response = client.put(url, json={"rol": "DOCENTE"}, headers=auth())
    else:
        response = client.post(url, headers=auth())

    assert (response.status_code, response.json()) == (404, {"error": "no_encontrado"})


@pytest.mark.parametrize(
    "claims",
    [{"act": None}, {"act": {"sub": "otro-svc"}}, {"roles": ["DOCENTE"]}],
    ids=["no-act", "other-actor", "not-admin"],
)
def test_tok_020_admin_routes_need_admin_role_and_admin_svc_actor(client, auth, engine, claims):
    """[TOK-020] Mismo 403 genérico, sin leer ni escribir."""
    target = client.post("/admin/usuarios", json=new_user(), headers=auth()).json()["usuario"]["id"]
    before = scalar(engine, "SELECT count(*) FROM usuario")

    responses = [
        client.get("/admin/usuarios", headers=auth(**claims)),
        client.post("/admin/usuarios", json=new_user(), headers=auth(**claims)),
        client.put(f"/admin/usuarios/{target}/rol", json={"rol": "ADMIN"}, headers=auth(**claims)),
        client.post(f"/admin/usuarios/{target}/desactivacion", headers=auth(**claims)),
    ]

    assert [r.status_code for r in responses] == [403] * 4
    assert all(r.json() == {"error": "prohibido"} for r in responses)
    assert scalar(engine, "SELECT count(*) FROM usuario") == before
    assert scalar(engine, "SELECT estado FROM usuario WHERE id = :id", id=target) == "ACTIVO"
    assert repository_roles(engine, target) == ["ESTUDIANTE"]


def repository_roles(engine, user_id):
    query = (
        "SELECT r.codigo FROM usuario_rol u JOIN rol r ON r.id = u.rol_id WHERE u.usuario_id = :id"
    )
    return [str(code) for (code,) in rows(engine, query, id=user_id)]


def test_tok_020_act_is_rejected_outside_admin_routes(client, signing_key):
    """[TOK-020] Un token intercambiado es 401 en otra ruta (contrato, «Autenticación»)."""
    token = internal_token(signing_key, act={"sub": "admin-svc"})

    response = client.post(
        "/password",
        json={"email": "nadie@universidad.test", "password": "x" * 12, "ip": "203.0.113.7"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})


def test_tok_020_act_is_rejected_on_a_presession_route(client, signing_key):
    """[TOK-020] `/totp` rechaza `act` en un token de presesión por lo demás válido."""
    subject = str(uuid.uuid4())
    body = {"sesion_ref": str(uuid.uuid4()), "codigo": "123456", "ip": "203.0.113.7"}

    def post(**claims):
        token = internal_token(signing_key, sub=subject, **claims)
        return client.post("/totp", json=body, headers={"Authorization": f"Bearer {token}"})

    accepted, rejected = post(), post(act={"sub": "admin-svc"})

    assert accepted.json()["error"] == "verificacion_no_superada"  # el token sí se admite
    assert (rejected.status_code, rejected.json()) == (401, {"error": "no_autorizado"})


def test_adm_008_temporary_password_response_is_not_cacheable(client, auth):
    """[ADM-008] La respuesta que lleva la contraseña no se guarda en ninguna caché (R11)."""
    response = client.post("/admin/usuarios", json=new_user(), headers=auth())

    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "claims", [{"aud": "admin-svc"}, {"amr": None}], ids=["foreign-aud", "no-amr"]
)
def test_tok_020_admin_routes_reject_an_invalid_token(client, auth, claims):
    """[TOK-020] Un token de otro servicio o sin sesión es 401."""
    response = client.get("/admin/usuarios", headers=auth(**claims))

    assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})


@pytest.mark.parametrize("name", [r"Nombre\u0000", r"Nombre\ud800"], ids=["nul", "surrogate"])
def test_adm_004_unstorable_name_is_invalid_data(client, auth, name):
    """[ADM-004] Texto que PostgreSQL no puede guardar: 400, no 500 (R14)."""
    body = f'{{"email": "{uuid.uuid4()}@universidad.test", "nombre_completo": "{name}", '
    body += '"rol": "ESTUDIANTE"}'

    response = client.post(
        "/admin/usuarios", content=body, headers=auth() | {"Content-Type": "application/json"}
    )

    assert (response.status_code, response.json()) == (400, {"error": "solicitud_invalida"})


def test_adm_003_creation_respects_the_argon2_limit(engine, repository, signing_key, auth):
    """[ADM-003] Calcular el hash gasta la misma memoria que verificar: ocupa un hueco."""
    verifier = PasswordVerifier(concurrency=1, max_wait_s=0.01)
    client = TestClient(
        create_app(
            repository=repository,
            key_resolver={KID: signing_key.public_key()}.get,
            verifier=verifier,
        )
    )
    before = scalar(engine, "SELECT count(*) FROM usuario")

    with verifier.slot():
        response = client.post("/admin/usuarios", json=new_user(), headers=auth())

    assert (response.status_code, response.json()) == (503, {"error": "servicio_no_disponible"})
    assert scalar(engine, "SELECT count(*) FROM usuario") == before
