"""TOTP contra PostgreSQL real: cifrado en reposo, anti-replay y contadores atómicos."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from support import KID, NOW, TOTP_SECRET, ec_key, internal_token, totp_code, totp_step

from app.second_factor import TotpCompletion

IP = "203.0.113.7"
LOCK = timedelta(minutes=15)
LIMIT = 5


@pytest.fixture
def cipher():
    from app.totp_cipher import TotpCipher

    return TotpCipher("material-de-clave-ficticio", key_id="k1")


@pytest.fixture
def totp_repository(engine, cipher):
    from app.repository import SqlRepository

    return SqlRepository(engine, totp_cipher=cipher)


@pytest.fixture
def add_totp(engine, cipher):
    def add(user_id, *, secret=TOTP_SECRET, active=True, last_step=None):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO factor_totp (id, usuario_id, secreto_cifrado, key_id, "
                    "activado_en, ultimo_paso_usado) VALUES (:fid, :id, :blob, :kid, "
                    "CASE WHEN :active THEN now() END, :step)"
                ),
                {
                    "fid": uuid.uuid4(),
                    "id": user_id,
                    "blob": cipher.encrypt(secret, user_id=user_id),
                    "kid": cipher.key_id,
                    "active": active,
                    "step": last_step,
                },
            )

    return add


@pytest.fixture
def make_session(engine):
    def make(user_id, state="PENDIENTE_TOTP"):
        session_id = uuid.uuid4()
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO sesion (id, usuario_id, estado, ip) "
                    "VALUES (:id, :u, CAST(:state AS sesion_estado), :ip)"
                ),
                {"id": session_id, "u": user_id, "state": state, "ip": IP},
            )
        return session_id

    return make


def _complete(repository, user_id, session_id, step):
    return repository.complete_totp_success(
        session_id,
        user_id=user_id,
        step=step,
        state="ACTIVA",
        amr=["pwd", "otp"],
        ip=IP,
        correlation_id=uuid.uuid4(),
    )


def _fail(repository, user_id, session_id, *, ip=IP, correlation_id=None):
    return repository.register_totp_failure(
        user_id,
        session_id,
        session_limit=LIMIT,
        account_limit=LIMIT,
        lock_for=LOCK,
        ip=ip,
        correlation_id=correlation_id or uuid.uuid4(),
    )


def _row(engine, sql, **params):
    with engine.connect() as connection:
        return connection.execute(text(sql), params).one()


def test_aut_020_el_secreto_se_guarda_cifrado_y_el_repositorio_lo_devuelve_en_claro(
    engine, totp_repository, make_user, add_totp
):
    """[AUT-020] [R8] En la fila no está el secreto; `get_totp` lo entrega descifrado."""
    user_id, _ = make_user()
    add_totp(user_id, last_step=41)

    stored = _row(
        engine, "SELECT secreto_cifrado, key_id FROM factor_totp WHERE usuario_id = :u", u=user_id
    )
    factor = totp_repository.get_totp(user_id)

    assert TOTP_SECRET not in bytes(stored.secreto_cifrado)
    assert stored.key_id == "k1"
    assert (factor.secret, factor.active, factor.last_step) == (TOTP_SECRET, True, 41)


def test_aut_019_un_secreto_provisional_se_distingue_del_activo(
    totp_repository, make_user, add_totp
):
    """[AUT-019] `activado_en` nulo: `active = False`."""
    user_id, _ = make_user()
    add_totp(user_id, active=False)

    assert totp_repository.get_totp(user_id).active is False
    assert totp_repository.get_totp(uuid.uuid4()) is None


def test_aut_020_un_secreto_copiado_a_otro_usuario_falla_cerrado(
    engine, totp_repository, make_user, add_totp
):
    """[AUT-020] El cifrado va ligado al usuario: no se descifra en la fila de otro."""
    from app.totp_cipher import TotpCipherError

    owner, _ = make_user()
    other, _ = make_user()
    add_totp(owner)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO factor_totp (id, usuario_id, secreto_cifrado, key_id, activado_en) "
                "SELECT gen_random_uuid(), :other, secreto_cifrado, key_id, now() "
                "FROM factor_totp WHERE usuario_id = :owner"
            ),
            {"owner": owner, "other": other},
        )

    with pytest.raises(TotpCipherError):
        totp_repository.get_totp(other)


def test_aut_008_un_paso_solo_se_acepta_una_vez_aunque_lleguen_a_la_vez(
    engine, totp_repository, make_user, make_session, add_totp
):
    """[AUT-008] 12 envíos simultáneos del mismo paso desde presesiones distintas: uno."""
    user_id, _ = make_user()
    add_totp(user_id)
    step = totp_step()
    sessions = [make_session(user_id) for _ in range(12)]
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda s: _complete(totp_repository, user_id, s, step), sessions))

    assert results.count(TotpCompletion.COMPLETED) == 1
    assert results.count(TotpCompletion.STEP_REJECTED) == 11
    later = make_session(user_id)
    assert _complete(totp_repository, user_id, later, step - 1) is TotpCompletion.STEP_REJECTED
    assert _complete(totp_repository, user_id, later, step + 1) is TotpCompletion.COMPLETED
    attempts = _row(
        engine, "SELECT count(*) AS n FROM intento_autenticacion WHERE usuario_id = :u", u=user_id
    )
    assert attempts.n == 2, "un paso rechazado no escribe nada en esta transacción"
    stored = _row(
        engine, "SELECT ultimo_paso_usado AS s FROM factor_totp WHERE usuario_id = :u", u=user_id
    )
    assert stored.s == step + 1


def test_aut_012_con_la_cuenta_bloqueada_no_se_acepta_ningun_paso(
    engine, totp_repository, make_user, make_session, add_totp
):
    """[AUT-012] El bloqueo se comprueba dentro de la sentencia atómica, no antes."""
    user_id, _ = make_user()
    add_totp(user_id)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO estado_bloqueo (usuario_id, cuenta_bloqueada_hasta) "
                "VALUES (:u, now() + interval '10 minutes')"
            ),
            {"u": user_id},
        )

    result = _complete(totp_repository, user_id, make_session(user_id), totp_step())

    assert result is TotpCompletion.STEP_REJECTED
    stored = _row(
        engine, "SELECT ultimo_paso_usado AS s FROM factor_totp WHERE usuario_id = :u", u=user_id
    )
    assert stored.s is None


def test_aut_008_un_secreto_provisional_no_acepta_pasos(
    totp_repository, make_user, make_session, add_totp
):
    """[AUT-019] Triangula: sin `activado_en` no se consume ningún paso."""
    user_id, _ = make_user()
    add_totp(user_id, active=False)

    result = _complete(totp_repository, user_id, make_session(user_id), totp_step())

    assert result is TotpCompletion.STEP_REJECTED


def test_aut_011_el_quinto_fallo_de_la_presesion_la_revoca(
    engine, totp_repository, make_user, make_session
):
    """[AUT-011] Contador por presesión en `sesion.fallos_totp`; al quinto, REVOCADA."""
    user_id, _ = make_user()
    session_id = make_session(user_id)

    outcomes = [_fail(totp_repository, user_id, session_id) for _ in range(LIMIT)]

    assert [o.session_failures for o in outcomes] == [1, 2, 3, 4, 5]
    row = _row(
        engine,
        "SELECT estado::text AS estado, revocada_en, motivo_revocacion, fallos_totp "
        "FROM sesion WHERE id = :id",
        id=session_id,
    )
    assert (row.estado, row.motivo_revocacion) == ("REVOCADA", "TOTP_FALLIDO")
    assert row.revocada_en is not None


def test_aut_012_cinco_fallos_en_presesiones_distintas_bloquean_y_reinician_el_contador(
    engine, totp_repository, make_user, make_session
):
    """[AUT-012] B1: al bloquear, `fallos_totp = 0` en la misma sentencia."""
    user_id, _ = make_user()
    outcomes = [_fail(totp_repository, user_id, make_session(user_id)) for _ in range(LIMIT)]

    assert [o.locked_until for o in outcomes[:-1]] == [None] * (LIMIT - 1)
    locked_until = outcomes[-1].locked_until
    assert locked_until is not None
    assert abs((locked_until - datetime.now(UTC)) - LOCK) < timedelta(seconds=10)
    row = _row(engine, "SELECT fallos_totp FROM estado_bloqueo WHERE usuario_id = :u", u=user_id)
    assert row.fallos_totp == 0


def _attempts(engine, user_id):
    with engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT factor::text AS factor, resultado::text AS resultado, host(ip) AS ip, "
                "correlation_id FROM intento_autenticacion WHERE usuario_id = :u ORDER BY id"
            ),
            {"u": user_id},
        ).all()


def test_aut_011_cada_fallo_deja_su_intento_en_la_misma_transaccion(
    engine, totp_repository, make_user, make_session
):
    """[AUT-011] [AUT-012] #204: contadores e intento juntos; el quinto fallo es `BLOQUEADO`."""
    user_id, _ = make_user()
    correlation_ids = [uuid.uuid4() for _ in range(LIMIT)]

    for correlation_id in correlation_ids:
        _fail(totp_repository, user_id, make_session(user_id), correlation_id=correlation_id)

    rows = _attempts(engine, user_id)
    assert [(r.factor, r.resultado, r.ip) for r in rows] == [("TOTP", "FALLO_CREDENCIAL", IP)] * (
        LIMIT - 1
    ) + [("TOTP", "BLOQUEADO", IP)]
    assert [r.correlation_id for r in rows] == correlation_ids


def test_aut_011_si_no_se_puede_registrar_el_intento_no_cuenta_el_fallo(
    engine, totp_repository, make_user, make_session
):
    """[AUT-011] [AUT-012] #204: un fallo sin traza no cuenta, ni en la presesión ni la cuenta."""
    user_id, _ = make_user()
    session_id = make_session(user_id)

    with pytest.raises(DBAPIError):
        _fail(totp_repository, user_id, session_id, ip="no-es-una-ip")

    session = _row(engine, "SELECT fallos_totp FROM sesion WHERE id = :id", id=session_id)
    account = _row(
        engine, "SELECT count(*) AS n FROM estado_bloqueo WHERE usuario_id = :u", u=user_id
    )
    assert session.fallos_totp == 0
    assert account.n == 0
    assert _attempts(engine, user_id) == []


def test_aut_012_vencido_el_bloqueo_hay_cinco_intentos_nuevos(
    engine, totp_repository, make_user, make_session
):
    """[AUT-012] ADR-0018: igual que con la contraseña, el bloqueo vencido da cinco nuevos."""
    user_id, _ = make_user()
    for _ in range(LIMIT):
        _fail(totp_repository, user_id, make_session(user_id))
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE estado_bloqueo SET cuenta_bloqueada_hasta = now() - interval '1 second' "
                "WHERE usuario_id = :u"
            ),
            {"u": user_id},
        )

    later = [_fail(totp_repository, user_id, make_session(user_id)) for _ in range(LIMIT)]

    assert [o.locked_until for o in later[:-1]] == [None] * (LIMIT - 1)
    assert later[-1].locked_until is not None


def test_aut_012_fallos_concurrentes_no_se_pierden_y_bloquean_una_sola_vez(
    engine, totp_repository, make_user, make_session
):
    """[AUT-012] 24 fallos simultáneos desde 4: bloquea una vez, reinicia y quedan 23."""
    user_id, _ = make_user()
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO estado_bloqueo (usuario_id, fallos_totp) VALUES (:u, 4)"),
            {"u": user_id},
        )
    session_id = make_session(user_id)
    with ThreadPoolExecutor(max_workers=12) as pool:
        outcomes = list(pool.map(lambda _: _fail(totp_repository, user_id, session_id), range(24)))

    account = _row(
        engine,
        "SELECT fallos_totp, cuenta_bloqueada_hasta FROM estado_bloqueo WHERE usuario_id = :u",
        u=user_id,
    )
    session = _row(engine, "SELECT fallos_totp FROM sesion WHERE id = :id", id=session_id)
    assert account.fallos_totp == 23, "se perdió un incremento o se bloqueó más de una vez"
    assert session.fallos_totp == 24
    assert {o.locked_until for o in outcomes} == {account.cuenta_bloqueada_hasta}


def test_aut_007_completar_la_sesion_solo_desde_una_presesion_de_segundo_factor(
    engine, totp_repository, make_user, make_session, add_totp
):
    """[AUT-007] Una sesión ya revocada no se resucita con un código válido tardío."""
    user_id, _ = make_user()
    pending = make_session(user_id, "PENDIENTE_TOTP")
    revoked = make_session(user_id, "REVOCADA")

    add_totp(user_id)
    step = totp_step()

    assert _complete(totp_repository, user_id, pending, step) is TotpCompletion.COMPLETED
    closed = _complete(totp_repository, user_id, revoked, step + 1)
    assert closed is TotpCompletion.SESSION_CLOSED
    with engine.connect() as connection:
        results = connection.execute(
            text(
                "SELECT resultado::text FROM intento_autenticacion WHERE usuario_id = :u "
                "ORDER BY resultado::text"
            ),
            {"u": user_id},
        ).scalars()
        assert list(results) == ["FALLO_CREDENCIAL", "OK"]
    states = {
        sid: _row(engine, "SELECT estado::text AS e, amr FROM sesion WHERE id = :id", id=sid)
        for sid in (pending, revoked)
    }
    assert (states[pending].e, states[pending].amr) == ("ACTIVA", ["pwd", "otp"])
    assert states[revoked].e == "REVOCADA"


def test_aut_007_los_roles_salen_de_usuario_rol(engine, totp_repository, make_user):
    """[AUT-007] La aserción lleva los códigos de rol asignados."""
    user_id, _ = make_user()
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO usuario_rol (usuario_id, rol_id) "
                "SELECT :u, id FROM rol WHERE codigo::text IN ('ESTUDIANTE', 'DOCENTE')"
            ),
            {"u": user_id},
        )

    assert sorted(totp_repository.roles(user_id)) == ["DOCENTE", "ESTUDIANTE"]
    assert totp_repository.roles(make_user()[0]) == []


def test_aut_007_totp_de_extremo_a_extremo_con_filas_reales(
    engine, totp_repository, make_user, add_totp, make_session
):
    """[AUT-007] [AUT-008] [AUT-006] Aserción firmada, sesión ACTIVA y la repetición rechazada."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    user_id, _ = make_user()
    add_totp(user_id)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO estado_bloqueo (usuario_id, rostro_enrolado) VALUES (:u, true) "
                "ON CONFLICT (usuario_id) DO UPDATE SET rostro_enrolado = true"
            ),
            {"u": user_id},
        )
        # AUT-023: `ACTIVA` exige además un consentimiento biométrico vigente.
        connection.execute(
            text(
                "INSERT INTO consentimiento_biometrico (id, usuario_id, version_texto, "
                "finalidad, ip, evidencia_hash) VALUES (:id, :u, '1.0', 'AUTENTICACION', "
                ":ip, :h)"
            ),
            {"id": uuid.uuid4(), "u": user_id, "ip": IP, "h": "a" * 64},
        )
        connection.execute(
            text(
                "INSERT INTO usuario_rol (usuario_id, rol_id) "
                "SELECT :u, id FROM rol WHERE codigo::text = 'ESTUDIANTE'"
            ),
            {"u": user_id},
        )
    first, second = make_session(user_id), make_session(user_id)
    key, assertion_key = ec_key(), ec_key()
    client = TestClient(
        create_app(
            repository=totp_repository,
            key_resolver={KID: key.public_key()}.get,
            assertion_key=assertion_key,
            clock=lambda: NOW,
        )
    )
    headers = {"Authorization": f"Bearer {internal_token(key, sub=str(user_id))}"}

    def send(session_id, code):
        return client.post(
            "/totp", json={"sesion_ref": str(session_id), "codigo": code, "ip": IP}, headers=headers
        )

    ok = send(first, totp_code())
    replay = send(second, totp_code())

    assert ok.status_code == 200
    claims = jwt.decode(
        ok.json()["asercion"], assertion_key.public_key(), algorithms=["ES256"], audience="bff"
    )
    assert (claims["sub"], claims["roles"], claims["amr"]) == (
        str(user_id),
        ["ESTUDIANTE"],
        ["pwd", "otp"],
    )
    assert replay.status_code == 401
    assert replay.json() == {"error": "verificacion_no_superada", "presesion_terminada": False}
    session = _row(engine, "SELECT estado::text AS e, amr FROM sesion WHERE id = :id", id=first)
    assert (session.e, session.amr) == ("ACTIVA", ["pwd", "otp"])
    results = _row(
        engine,
        "SELECT array_agg(resultado::text ORDER BY id) AS r FROM intento_autenticacion "
        "WHERE usuario_id = :u AND factor = 'TOTP'",
        u=user_id,
    )
    assert results.r == ["OK", "FALLO_CREDENCIAL"]


def test_r13_la_migracion_0003_solo_expande(engine):
    """[AUT-012] R13: columnas nuevas con valor por defecto y roles sembrados."""
    columns = {
        (r.table_name, r.column_name): r
        for r in engine.connect().execute(
            text(
                "SELECT table_name, column_name, column_default, is_nullable "
                "FROM information_schema.columns "
                "WHERE (table_name, column_name) IN (('sesion', 'fallos_totp'), "
                "('estado_bloqueo', 'fallos_totp'))"
            )
        )
    }
    assert set(columns) == {("sesion", "fallos_totp"), ("estado_bloqueo", "fallos_totp")}
    assert all(c.column_default == "0" and c.is_nullable == "NO" for c in columns.values())
    roles = engine.connect().execute(text("SELECT codigo::text FROM rol")).scalars().all()
    assert sorted(roles) == ["ADMIN", "BIBLIOTECARIO", "DOCENTE", "ESTUDIANTE"]


@pytest.fixture
def break_write(engine):
    """Hace fallar en PostgreSQL una escritura de las filas de un usuario concreto."""
    created = []

    def break_on(table, event, user_id):
        name = f"falla_{uuid.uuid4().hex}"
        with engine.begin() as connection:
            connection.execute(
                text(
                    f"CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS "
                    "$$ BEGIN RAISE EXCEPTION 'fallo provocado'; END $$"
                )
            )
            connection.execute(
                text(
                    f"CREATE TRIGGER {name} BEFORE {event} ON {table} FOR EACH ROW "
                    f"WHEN (NEW.usuario_id = '{uuid.UUID(str(user_id))}') "
                    f"EXECUTE FUNCTION {name}()"
                )
            )
        created.append((name, table))

    def repair():
        with engine.begin() as connection:
            while created:
                name, table = created.pop()
                connection.execute(text(f"DROP TRIGGER {name} ON {table}"))
                connection.execute(text(f"DROP FUNCTION {name}()"))

    break_on.repair = repair
    yield break_on
    repair()


@pytest.mark.parametrize(
    ("table", "event"),
    [("sesion", "UPDATE"), ("intento_autenticacion", "INSERT")],
    ids=["falla-la-sesion", "falla-el-intento"],
)
def test_aut_006_si_falla_la_transaccion_no_queda_intento_y_la_sesion_sigue_pendiente(
    engine, totp_repository, make_user, make_session, add_totp, break_write, table, event
):
    """[AUT-006] [AUT-007] Sesión y auditoría se confirman juntas o ninguna."""
    from app.second_factor import verify_totp

    user_id, _ = make_user()
    add_totp(user_id)
    session_id = make_session(user_id)
    break_write(table, event, user_id)
    assertion_key = ec_key()

    def verify():
        return verify_totp(
            totp_repository,
            user_id=user_id,
            session_id=session_id,
            code=totp_code(),
            ip=IP,
            correlation_id=uuid.uuid4(),
            now=NOW,
            assertion_key=assertion_key,
        )

    with pytest.raises(DBAPIError, match="fallo provocado"):
        verify()

    factor = _row(
        engine, "SELECT ultimo_paso_usado AS s FROM factor_totp WHERE usuario_id = :u", u=user_id
    )
    attempts = _row(
        engine, "SELECT count(*) AS n FROM intento_autenticacion WHERE usuario_id = :u", u=user_id
    )
    session = _row(
        engine, "SELECT estado::text AS e, amr FROM sesion WHERE id = :id", id=session_id
    )
    assert attempts.n == 0
    assert session.e == "PENDIENTE_TOTP"
    assert not session.amr
    assert factor.s is None, "el paso se consumió sin sesión ni intento (#156)"

    break_write.repair()
    assert verify().assertion is not None, "el mismo código debe servir al reintentar"
