"""Primer ingreso: la contraseña temporal no recibe FACE ni TOTP como siguiente factor."""

import pytest

# Orden del contrato `POST /password`: CAMBIO_PASSWORD, CONFIGURAR_TOTP, TOTP, FACE.
CASES = [
    ({"must_change_password": True}, "CAMBIO_PASSWORD", "PENDIENTE_CAMBIO_PASSWORD"),
    (
        {"must_change_password": True, "totp_active": False, "face_enrolled": False},
        "CAMBIO_PASSWORD",
        "PENDIENTE_CAMBIO_PASSWORD",
    ),
    ({"totp_active": False}, "CONFIGURAR_TOTP", "PENDIENTE_CONFIG_TOTP"),
    (
        {"totp_active": False, "biometrics_disabled": True},
        "CONFIGURAR_TOTP",
        "PENDIENTE_CONFIG_TOTP",
    ),
    ({"totp_active": True, "face_enrolled": False}, "TOTP", "PENDIENTE_TOTP"),
    ({"totp_active": True}, "FACE", "PENDIENTE_ROSTRO"),
]


@pytest.mark.parametrize(("fields", "factor", "state"), CASES)
def test_aut_015_el_siguiente_factor_sigue_el_orden_del_contrato(
    login, add_account, repository, fields, factor, state
):
    """[AUT-015] [AUT-003] Contraseña temporal → cambio; sin TOTP activo → configurarlo."""
    add_account(**fields)

    response = login()

    assert response.status_code == 200
    assert response.json()["siguiente_factor"] == factor
    assert repository.sessions[0]["state"] == state
    assert set(response.json()) == {"usuario_ref", "sesion_ref", "siguiente_factor"}
    assert "set-cookie" not in response.headers
