"""`find_profile` contra `auth-db`."""

import uuid

from sqlalchemy import text


def test_aut_023_el_perfil_lee_nombre_y_rostro_registrado(repository, engine, make_user):
    """[AUT-023] Sin fila en `estado_bloqueo` el usuario cuenta como sin rostro."""
    user_id, _ = make_user()

    before = repository.find_profile(user_id)
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO estado_bloqueo (usuario_id, rostro_enrolado) VALUES (:id, true)"),
            {"id": user_id},
        )
    after = repository.find_profile(user_id)

    assert (before.full_name, before.face_enrolled) == ("Persona de prueba", False)
    assert (after.full_name, after.face_enrolled) == ("Persona de prueba", True)


def test_aut_023_el_perfil_de_un_usuario_inexistente_es_nulo(repository):
    """[AUT-023] Fallo cerrado: sin fila no hay perfil."""
    assert repository.find_profile(uuid.uuid4()) is None
