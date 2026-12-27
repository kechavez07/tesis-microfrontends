"""Primer ingreso contra PostgreSQL real: contraseña, TOTP y consentimiento (AUT, BIO)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from support import TOTP_SECRET

from app.second_factor import TotpCompletion

IP = "203.0.113.7"
EVIDENCE = "a" * 64


@pytest.fixture
def cipher():
    from app.totp_cipher import TotpCipher

    return TotpCipher("material-de-clave-ficticio", key_id="k1")


@pytest.fixture
def repo(engine, cipher):
    from app.repository import SqlRepository

    return SqlRepository(engine, totp_cipher=cipher)


@pytest.fixture
def make_session(engine):
    def make(user_id, state):
        session_id = uuid.uuid4()
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO sesion (id, usuario_id, estado, ip) "
                    "VALUES (:id, :u, CAST(:s AS sesion_estado), :ip)"
                ),
                {"id": session_id, "u": user_id, "s": state, "ip": IP},
            )
        return session_id

    return make


@pytest.fixture
def session_row(engine):
    def read(session_id):
        with engine.connect() as connection:
            return connection.execute(
                text(
                    "SELECT estado::text AS estado, amr, motivo_revocacion, revocada_en "
                    "FROM sesion WHERE id = :id"
                ),
                {"id": session_id},
            ).one()

    return read


@pytest.fixture
def credential(engine):
    def read(user_id):
        with engine.connect() as connection:
            return connection.execute(
                text(
                    "SELECT c.hash, c.debe_cambiar, c.cambiado_en, "
                    "coalesce(b.fallos_password, 0) AS fallos "
                    "FROM credencial_password c "
                    "LEFT JOIN estado_bloqueo b ON b.usuario_id = c.usuario_id "
                    "WHERE c.usuario_id = :id"
                ),
                {"id": user_id},
            ).one()

    return read


@pytest.fixture
def totp_row(engine):
    def read(user_id):
        with engine.connect() as connection:
            return connection.execute(
                text(
                    "SELECT secreto_cifrado, key_id, activado_en, ultimo_paso_usado "
                    "FROM factor_totp WHERE usuario_id = :id"
                ),
                {"id": user_id},
            ).one_or_none()

    return read


# --- Cambio de contraseña (AUT-016..018) ------------------------------------------------------


def test_aut_016_el_cambio_de_contraseña_es_atomico_y_revoca_las_demas_sesiones(
    repo, engine, make_user, make_session, session_row, credential
):
    """[AUT-016] Hash, `debe_cambiar`, `cambiado_en`, fallos, sesión y revocación, juntos."""
    user_id, _ = make_user(must_change=True, failures=3)
    old_hash = credential(user_id).hash
    current = make_session(user_id, "PENDIENTE_CAMBIO_PASSWORD")
    other = make_session(user_id, "PENDIENTE_TOTP")
    stranger = make_session(make_user()[0], "PENDIENTE_TOTP")
    before = credential(user_id).cambiado_en

    changed = repo.complete_password_change(
        user_id,
        current,
        old_hash=old_hash,
        new_hash="hash-nuevo",
        next_state="PENDIENTE_CONFIG_TOTP",
    )

    assert changed is True
    row = credential(user_id)
    assert (row.hash, row.debe_cambiar, row.fallos) == ("hash-nuevo", False, 0)
    assert row.cambiado_en >= before
    assert session_row(current).estado == "PENDIENTE_CONFIG_TOTP"
    revoked = session_row(other)
    assert (revoked.estado, revoked.motivo_revocacion) == ("REVOCADA", "CAMBIO_PASSWORD")
    assert revoked.revocada_en is not None
    assert session_row(stranger).estado == "PENDIENTE_TOTP"


def test_aut_016_el_cambio_compara_el_hash_y_si_cambio_no_pisa_nada(
    repo, make_user, make_session, session_row, credential
):
    """[AUT-016] Compara y cambia: con otro hash vigente no escribe ni revoca."""
    user_id, _ = make_user(must_change=True)
    current = make_session(user_id, "PENDIENTE_CAMBIO_PASSWORD")
    other = make_session(user_id, "PENDIENTE_TOTP")
    before = credential(user_id)

    changed = repo.complete_password_change(
        user_id, current, old_hash="hash-viejo-ajeno", new_hash="x", next_state="PENDIENTE_TOTP"
    )

    assert changed is False
    assert credential(user_id) == before
    assert session_row(current).estado == "PENDIENTE_CAMBIO_PASSWORD"
    assert session_row(other).estado == "PENDIENTE_TOTP"


@pytest.mark.parametrize("state", ["PENDIENTE_TOTP", "ACTIVA", "REVOCADA"])
def test_aut_019_el_cambio_exige_la_sesion_en_pendiente_de_cambio(
    repo, make_user, make_session, session_row, credential, state
):
    """[AUT-019] Otra sesión: `False` y todo se deshace (hash incluido)."""
    user_id, _ = make_user(must_change=True)
    session_id = make_session(user_id, state)
    before = credential(user_id)

    changed = repo.complete_password_change(
        user_id, session_id, old_hash=before.hash, new_hash="x", next_state="PENDIENTE_TOTP"
    )

    assert changed is False
    assert credential(user_id) == before
    assert session_row(session_id).estado == state


def test_aut_016_la_cuenta_cuenta_la_configuracion_del_totp_para_el_siguiente_factor(
    repo, make_user
):
    """[AUT-016] `find_account_by_id` expone el correo y si el TOTP está activado."""
    sin_totp, email = make_user(must_change=True)
    con_totp, _ = make_user(totp=True)

    first = repo.find_account_by_id(sin_totp)

    assert (first.email, first.totp_active, first.must_change_password) == (email, False, True)
    assert repo.find_account_by_id(con_totp).totp_active is True


# --- TOTP provisional y confirmación (AUT-020..022) -------------------------------------------


def test_aut_020_el_secreto_provisional_se_guarda_cifrado_y_se_sustituye(
    repo, make_user, totp_row, cipher
):
    """[AUT-020] Cifrado con `key_id`, `activado_en` nulo; la segunda llamada lo sustituye."""
    user_id, _ = make_user()

    assert repo.replace_provisional_totp(user_id, TOTP_SECRET) is True
    first = totp_row(user_id)
    assert TOTP_SECRET not in bytes(first.secreto_cifrado)
    assert cipher.decrypt(bytes(first.secreto_cifrado), user_id=user_id, key_id="k1") == TOTP_SECRET
    assert (first.key_id, first.activado_en, first.ultimo_paso_usado) == ("k1", None, None)

    assert repo.replace_provisional_totp(user_id, b"0" * 20) is True
    second = totp_row(user_id)
    assert cipher.decrypt(bytes(second.secreto_cifrado), user_id=user_id, key_id="k1") == b"0" * 20
    assert repo.get_totp(user_id).secret == b"0" * 20


def test_aut_016_un_totp_activo_no_se_sustituye(repo, make_user, totp_row):
    """[AUT-016] `replace_provisional_totp` devuelve `False` y no toca la fila activa."""
    user_id, _ = make_user(totp=True)
    before = totp_row(user_id)

    assert repo.replace_provisional_totp(user_id, TOTP_SECRET) is False

    assert totp_row(user_id) == before


def test_aut_021_confirmar_activa_consume_el_paso_y_mueve_la_sesion(
    repo, engine, make_user, make_session, session_row, totp_row
):
    """[AUT-021] `activado_en`, paso, sesión `PENDIENTE_ENROLAMIENTO`, `amr` e intento OK."""
    user_id, _ = make_user()
    repo.replace_provisional_totp(user_id, TOTP_SECRET)
    session_id = make_session(user_id, "PENDIENTE_CONFIG_TOTP")
    correlation_id = uuid.uuid4()

    result = repo.activate_totp(
        session_id, user_id=user_id, step=57, ip=IP, correlation_id=correlation_id
    )

    assert result is TotpCompletion.COMPLETED
    factor = totp_row(user_id)
    assert (factor.activado_en is not None, factor.ultimo_paso_usado) == (True, 57)
    session = session_row(session_id)
    assert (session.estado, session.amr) == ("PENDIENTE_ENROLAMIENTO", ["pwd", "otp"])
    with engine.connect() as connection:
        attempts = connection.execute(
            text(
                "SELECT factor::text, resultado::text FROM intento_autenticacion "
                "WHERE correlation_id = :c"
            ),
            {"c": correlation_id},
        ).all()
    assert [tuple(a) for a in attempts] == [("TOTP", "OK")]


def test_aut_021_un_segundo_envio_del_mismo_codigo_no_activa_dos_veces(
    repo, make_user, make_session, session_row, totp_row
):
    """[AUT-021] Dos presesiones simultáneas: solo una activa; la otra queda sin cambios."""
    user_id, _ = make_user()
    repo.replace_provisional_totp(user_id, TOTP_SECRET)
    first = make_session(user_id, "PENDIENTE_CONFIG_TOTP")
    second = make_session(user_id, "PENDIENTE_CONFIG_TOTP")
    args = {"user_id": user_id, "step": 9, "ip": IP, "correlation_id": uuid.uuid4()}

    assert repo.activate_totp(first, **args) is TotpCompletion.COMPLETED
    assert repo.activate_totp(second, **args) is TotpCompletion.STEP_REJECTED

    assert session_row(second).estado == "PENDIENTE_CONFIG_TOTP"
    assert totp_row(user_id).ultimo_paso_usado == 9


@pytest.mark.parametrize("state", ["PENDIENTE_TOTP", "ACTIVA", "REVOCADA"])
def test_aut_019_confirmar_con_la_sesion_cerrada_no_activa_nada(
    repo, make_user, make_session, session_row, totp_row, state
):
    """[AUT-019] Sesión fuera de `PENDIENTE_CONFIG_TOTP`: nada se activa y sigue provisional."""
    user_id, _ = make_user()
    repo.replace_provisional_totp(user_id, TOTP_SECRET)
    session_id = make_session(user_id, state)

    result = repo.activate_totp(
        session_id, user_id=user_id, step=5, ip=IP, correlation_id=uuid.uuid4()
    )

    assert result is TotpCompletion.SESSION_CLOSED
    factor = totp_row(user_id)
    assert (factor.activado_en, factor.ultimo_paso_usado) == (None, None)
    assert session_row(session_id).estado == state


def test_aut_022_con_la_cuenta_bloqueada_no_se_activa(
    repo, engine, make_user, make_session, session_row, totp_row
):
    """[AUT-022] `cuenta_bloqueada_hasta > now()`: `STEP_REJECTED`, `activado_en` nulo."""
    user_id, _ = make_user()
    repo.replace_provisional_totp(user_id, TOTP_SECRET)
    session_id = make_session(user_id, "PENDIENTE_CONFIG_TOTP")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO estado_bloqueo (usuario_id, cuenta_bloqueada_hasta) "
                "VALUES (:u, now() + interval '10 minutes') "
                "ON CONFLICT (usuario_id) DO UPDATE SET "
                "cuenta_bloqueada_hasta = now() + interval '10 minutes'"
            ),
            {"u": user_id},
        )

    result = repo.activate_totp(
        session_id, user_id=user_id, step=5, ip=IP, correlation_id=uuid.uuid4()
    )

    assert result is TotpCompletion.STEP_REJECTED
    assert totp_row(user_id).activado_en is None
    assert session_row(session_id).estado == "PENDIENTE_CONFIG_TOTP"


def test_aut_022_el_quinto_fallo_revoca_la_presesion_de_configuracion(
    repo, make_user, make_session, session_row
):
    """[AUT-022] [AUT-011] El límite por presesión también rige en `PENDIENTE_CONFIG_TOTP`."""
    user_id, _ = make_user()
    session_id = make_session(user_id, "PENDIENTE_CONFIG_TOTP")

    for _ in range(4):
        failure = repo.register_totp_failure(
            user_id,
            session_id,
            session_limit=5,
            account_limit=50,
            lock_for=timedelta(minutes=15),
            ip="203.0.113.7",
            correlation_id=uuid.uuid4(),
        )
        assert session_row(session_id).estado == "PENDIENTE_CONFIG_TOTP"
    last = repo.register_totp_failure(
        user_id,
        session_id,
        session_limit=5,
        account_limit=50,
        lock_for=timedelta(minutes=15),
        ip="203.0.113.7",
        correlation_id=uuid.uuid4(),
    )

    assert (failure.session_failures, last.session_failures) == (4, 5)
    row = session_row(session_id)
    assert (row.estado, row.motivo_revocacion) == ("REVOCADA", "TOTP_FALLIDO")


# --- Consentimiento (BIO-024..026) -------------------------------------------------------------


def consent_rows(engine, user_id):
    with engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT version_texto, finalidad, otorgado_en, revocado_en, suprimida_en, "
                "host(ip) AS ip, evidencia_hash FROM consentimiento_biometrico "
                "WHERE usuario_id = :u ORDER BY otorgado_en"
            ),
            {"u": user_id},
        ).all()


def grant(repo, user_id, *, version="1.0", at=None):
    repo.grant_consent(
        user_id,
        version=version,
        ip=IP,
        evidence_hash=EVIDENCE,
        granted_at=at or datetime.now(UTC),
    )


def test_bio_024_aceptar_inserta_el_consentimiento_con_su_evidencia(repo, engine, make_user):
    """[BIO-024] Versión, finalidad, fecha, IP y hash; `revocado_en` y `suprimida_en` nulos."""
    user_id, _ = make_user()
    at = datetime(2026, 5, 6, 7, 8, 9, 123456, tzinfo=UTC)

    grant(repo, user_id, at=at)

    [row] = consent_rows(engine, user_id)
    assert (row.version_texto, row.ip, row.evidencia_hash) == ("1.0", IP, EVIDENCE)
    assert row.otorgado_en == at
    assert row.finalidad
    assert (row.revocado_en, row.suprimida_en) == (None, None)


def test_bio_024_un_segundo_consentimiento_vigente_no_se_duplica(repo, engine, make_user):
    """[BIO-024] Índice parcial único: dos aceptaciones, una fila."""
    user_id, _ = make_user()

    grant(repo, user_id)
    grant(repo, user_id)

    assert len(consent_rows(engine, user_id)) == 1


def test_bio_024_la_base_rechaza_dos_vigentes_y_una_supresion_sin_revocacion(engine, make_user):
    """[BIO-024] Las restricciones valen aunque la aplicación falle."""
    user_id, _ = make_user()
    insert = text(
        "INSERT INTO consentimiento_biometrico (id, usuario_id, version_texto, finalidad, ip, "
        "evidencia_hash, revocado_en, suprimida_en) VALUES (:id, :u, '1.0', 'f', :ip, :h, "
        "CAST(:rev AS timestamptz), CAST(:sup AS timestamptz))"
    )

    def put(rev, sup):
        with engine.begin() as connection:
            connection.execute(
                insert,
                {"id": uuid.uuid4(), "u": user_id, "ip": IP, "h": EVIDENCE, "rev": rev, "sup": sup},
            )

    put(None, None)
    with pytest.raises(IntegrityError):
        put(None, None)  # segunda vigente
    with pytest.raises(IntegrityError):
        put(None, "2026-01-01T00:00:00Z")  # suprimida sin revocada


def test_aut_023_la_cuenta_y_el_perfil_leen_el_consentimiento_vigente(repo, engine, make_user):
    """[AUT-023] `consent_active` = hay un consentimiento sin `revocado_en`."""
    user_id, email = make_user()
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO estado_bloqueo (usuario_id, rostro_enrolado) VALUES (:u, true)"),
            {"u": user_id},
        )

    assert repo.find_account(email).consent_active is False
    assert repo.find_profile(user_id).consent_active is False

    grant(repo, user_id)
    assert repo.find_account(email).consent_active is True
    assert repo.find_account_by_id(user_id).consent_active is True
    assert repo.find_profile(user_id).consent_active is True
    assert repo.find_profile(user_id).enrollment_required is False

    repo.revoke_consent(user_id, correlation_id=uuid.uuid4())
    assert repo.find_account(email).consent_active is False
    assert repo.find_profile(user_id).enrollment_required is True


def test_bio_025_revocar_es_atomico_idempotente_y_deja_la_supresion_pendiente(
    repo, engine, make_user, make_session, session_row
):
    """[BIO-025] Consentimiento, rostro, TODAS las sesiones y auditoría; el original se conserva."""
    user_id, email = make_user()
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO estado_bloqueo (usuario_id, rostro_enrolado) VALUES (:u, true) "
                "ON CONFLICT (usuario_id) DO UPDATE SET rostro_enrolado = true"
            ),
            {"u": user_id},
        )
    grant(repo, user_id)
    sessions = [make_session(user_id, s) for s in ("ACTIVA", "ACTIVA", "PENDIENTE_ENROLAMIENTO")]
    stranger = make_session(make_user()[0], "ACTIVA")
    correlation_id = uuid.uuid4()

    revocation = repo.revoke_consent(user_id, correlation_id=correlation_id)

    [row] = consent_rows(engine, user_id)
    assert row.revocado_en == revocation.revoked_at
    assert (row.suprimida_en, revocation.deletion_pending) == (None, True)
    assert repo.find_account(email).face_enrolled is False
    for session_id in sessions:
        session = session_row(session_id)
        assert (session.estado, session.motivo_revocacion) == (
            "REVOCADA",
            "REVOCACION_CONSENTIMIENTO",
        )
    assert session_row(stranger).estado == "ACTIVA"
    with engine.connect() as connection:
        audits = connection.execute(
            text("SELECT accion, resultado, actor_id FROM auditoria WHERE correlation_id = :c"),
            {"c": correlation_id},
        ).all()
    assert [(a.accion, a.resultado, a.actor_id) for a in audits] == [
        ("REVOCACION_CONSENTIMIENTO", "OK", user_id)
    ]

    again = repo.revoke_consent(user_id, correlation_id=uuid.uuid4())
    assert again.revoked_at == revocation.revoked_at  # idempotente: no cambia `revocado_en`


def test_bio_025_confirmada_la_supresion_no_queda_pendiente(repo, engine, make_user):
    """[BIO-025] `mark_template_deleted`: `suprimida_en`, auditoría y no vuelve a ser pendiente."""
    user_id, _ = make_user()
    grant(repo, user_id)
    revocation = repo.revoke_consent(user_id, correlation_id=uuid.uuid4())
    correlation_id = uuid.uuid4()

    repo.mark_template_deleted(
        user_id, revoked_at=revocation.revoked_at, correlation_id=correlation_id
    )

    [row] = consent_rows(engine, user_id)
    assert row.suprimida_en is not None
    assert row.revocado_en == revocation.revoked_at
    with engine.connect() as connection:
        audits = (
            connection.execute(
                text("SELECT accion FROM auditoria WHERE correlation_id = :c"),
                {"c": correlation_id},
            )
            .scalars()
            .all()
        )
    assert audits == ["SUPRESION_PLANTILLA"]
    after = repo.revoke_consent(user_id, correlation_id=uuid.uuid4())
    assert (after.revoked_at, after.deletion_pending) == (revocation.revoked_at, False)


def test_bio_025_revocar_sin_ningun_consentimiento_cierra_sesiones_y_quita_el_rostro(
    repo, engine, make_user, make_session, session_row
):
    """[BIO-025] Enrolado antes de existir la tabla: sin fila que marcar, supresión pendiente."""
    user_id, email = make_user()
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO estado_bloqueo (usuario_id, rostro_enrolado) VALUES (:u, true)"),
            {"u": user_id},
        )
    session_id = make_session(user_id, "ACTIVA")

    revocation = repo.revoke_consent(user_id, correlation_id=uuid.uuid4())

    assert revocation.deletion_pending is True
    assert consent_rows(engine, user_id) == []
    assert repo.find_account(email).face_enrolled is False
    assert session_row(session_id).estado == "REVOCADA"


def test_bio_026_tras_revocar_el_siguiente_factor_es_totp_y_no_rostro(repo, engine, make_user):
    """[BIO-026] Con rostro, `/password` ofrece FACE; tras revocar, TOTP."""
    from app.login import _next_factor

    user_id, email = make_user(totp=True)
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO estado_bloqueo (usuario_id, rostro_enrolado) VALUES (:u, true)"),
            {"u": user_id},
        )
    grant(repo, user_id)
    assert _next_factor(repo.find_account(email))[0] == "FACE"

    repo.revoke_consent(user_id, correlation_id=uuid.uuid4())

    assert _next_factor(repo.find_account(email))[0] == "TOTP"
