"""Supresiones pendientes en `auth-db`: selección, bloqueo y marca (BIO-027)."""

import uuid

import pytest
from sqlalchemy import text


@pytest.fixture
def revoked(repository, make_user):
    """Usuario con consentimiento revocado y supresión sin confirmar."""

    def make():
        user_id, _ = make_user()
        with repository._engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO consentimiento_biometrico (id, usuario_id, version_texto, "
                    "finalidad, ip, evidencia_hash, revocado_en) VALUES (:id, :u, 'v1', "
                    "'AUTENTICACION', '203.0.113.7', :h, now())"
                ),
                {"id": uuid.uuid4(), "u": user_id, "h": "0" * 64},
            )
        return user_id

    return make


def consent_row(engine, user_id):
    with engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT revocado_en, suprimida_en FROM consentimiento_biometrico "
                "WHERE usuario_id = :u"
            ),
            {"u": user_id},
        ).one()


def audits(engine, user_id):
    with engine.connect() as connection:
        return (
            connection.execute(
                text("SELECT accion FROM auditoria WHERE actor_id = :u"), {"u": user_id}
            )
            .scalars()
            .all()
        )


def attempt(repository, user_id, answer):
    calls = []

    def call(revoked_at):
        calls.append(revoked_at)
        return answer(revoked_at)

    repository.complete_pending_deletion(user_id, call, correlation_id=uuid.uuid4())
    return calls


def test_bio_027_solo_lista_revocados_sin_supresion_confirmada(repository, make_user, revoked):
    """[BIO-027] Ni quien nunca revocó ni quien ya fue suprimido."""
    never, _ = make_user()
    pending, done = revoked(), revoked()
    attempt(repository, done, lambda _: True)

    listed = repository.pending_deletions()

    assert pending in listed
    assert never not in listed
    assert done not in listed


def test_bio_027_confirmada_marca_y_audita_una_sola_vez(repository, engine, revoked):
    """[BIO-027] Pasa el `revocado_en` original y no vuelve a llamar."""
    user_id = revoked()
    original = consent_row(engine, user_id).revocado_en

    first = attempt(repository, user_id, lambda _: True)
    deleted_at = consent_row(engine, user_id).suprimida_en
    second = attempt(repository, user_id, lambda _: True)

    assert (first, second) == ([original], [])
    assert deleted_at is not None
    assert consent_row(engine, user_id) == (original, deleted_at)
    assert audits(engine, user_id) == ["SUPRESION_PLANTILLA"]


def test_bio_027_sin_confirmacion_no_escribe_nada(repository, engine, revoked):
    """[BIO-027] `suprimida_en` sigue nulo y no hay auditoría."""
    user_id = revoked()

    assert len(attempt(repository, user_id, lambda _: False)) == 1

    assert consent_row(engine, user_id).suprimida_en is None
    assert audits(engine, user_id) == []


def test_bio_027_una_supresion_en_curso_no_la_repite_otra_replica(repository, engine, revoked):
    """[BIO-027] `FOR UPDATE SKIP LOCKED`: la segunda réplica no espera ni llama."""
    user_id = revoked()
    inner = []

    def first_replica(_):
        inner.extend(attempt(repository, user_id, lambda _: True))
        return True

    attempt(repository, user_id, first_replica)

    assert inner == []
    assert audits(engine, user_id) == ["SUPRESION_PLANTILLA"]


def test_bio_027_marcar_dos_veces_no_duplica_la_auditoria(repository, engine, revoked):
    """[BIO-025] [BIO-027] La ruta de revocación y la tarea pueden confirmar la misma supresión."""
    user_id = revoked()
    revoked_at = consent_row(engine, user_id).revocado_en
    attempt(repository, user_id, lambda _: True)

    repository.mark_template_deleted(user_id, revoked_at=revoked_at, correlation_id=uuid.uuid4())

    assert audits(engine, user_id) == ["SUPRESION_PLANTILLA"]
