"""Tablas del primer factor (diagrama 6). Solo hacia adelante (R13)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TIMESTAMP = sa.DateTime(timezone=True)


def _now(name: str) -> sa.Column:
    return sa.Column(name, TIMESTAMP, nullable=False, server_default=sa.func.now())


def _user_fk(**kwargs) -> sa.Column:
    return sa.Column("usuario_id", sa.Uuid, sa.ForeignKey("usuario.id"), **kwargs)


def _counter(name: str) -> sa.Column:
    return sa.Column(name, sa.Integer, nullable=False, server_default=sa.text("0"))


def _flag(name: str) -> sa.Column:
    return sa.Column(name, sa.Boolean, nullable=False, server_default=sa.text("false"))


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.create_table(
        "usuario",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("email", postgresql.CITEXT, nullable=False, unique=True),
        sa.Column("nombre_completo", sa.String(150), nullable=False),
        sa.Column(
            "estado",
            postgresql.ENUM("ACTIVO", "SUSPENDIDO", "BLOQUEADO", name="usuario_estado"),
            nullable=False,
        ),
        _now("creado_en"),
        _now("actualizado_en"),
    )
    op.create_table(
        "credencial_password",
        _user_fk(primary_key=True),
        sa.Column("hash", sa.Text, nullable=False),
        _now("cambiado_en"),
        _flag("debe_cambiar"),
    )
    op.create_table(
        "estado_bloqueo",
        _user_fk(primary_key=True),
        _counter("fallos_password"),
        _counter("fallos_rostro_consecutivos"),
        _counter("fallos_rostro_acumulados"),
        sa.Column("bloqueado_hasta", TIMESTAMP),
        _flag("biometria_deshabilitada"),
        _flag("rostro_enrolado"),
    )
    op.create_table(
        "sesion",
        sa.Column("id", sa.Uuid, primary_key=True),
        _user_fk(nullable=False),
        sa.Column("sid_hash", sa.String(64)),
        sa.Column(
            "estado",
            postgresql.ENUM(
                "PENDIENTE_ROSTRO",
                "PENDIENTE_TOTP",
                "PENDIENTE_CAMBIO_PASSWORD",
                "PENDIENTE_CONFIG_TOTP",
                "PENDIENTE_ENROLAMIENTO",
                "ACTIVA",
                "EXPIRADA",
                "REVOCADA",
                name="sesion_estado",
            ),
            nullable=False,
        ),
        sa.Column("amr", postgresql.ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("ip", postgresql.INET, nullable=False),
        sa.Column("user_agent_hash", sa.String(64)),
        _now("creada_en"),
        _now("ultima_actividad"),
        sa.Column("expira_absoluta", TIMESTAMP),
        sa.Column("revocada_en", TIMESTAMP),
        sa.Column("motivo_revocacion", sa.String),
    )
    op.create_index("ix_sesion_usuario_estado", "sesion", ["usuario_id", "estado"])
    op.create_table(
        "intento_autenticacion",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        _user_fk(),
        sa.Column(
            "factor",
            postgresql.ENUM("PASSWORD", "FACE", "TOTP", name="factor_autenticacion"),
            nullable=False,
        ),
        sa.Column(
            "resultado",
            postgresql.ENUM(
                "OK",
                "FALLO_CREDENCIAL",
                "FALLO_MATCH",
                "FALLO_PAD",
                "NONCE_INVALIDO",
                "BLOQUEADO",
                name="resultado_intento",
            ),
            nullable=False,
        ),
        sa.Column("puntaje_match", sa.Numeric(5, 4)),
        sa.Column("ip", postgresql.INET, nullable=False),
        sa.Column("correlation_id", sa.Uuid, nullable=False),
        _now("creado_en"),
    )
    op.create_index(
        "ix_intento_usuario_creado", "intento_autenticacion", ["usuario_id", "creado_en"]
    )
    op.create_table(
        "auditoria",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("correlation_id", sa.Uuid, nullable=False),
        sa.Column("actor_id", sa.Uuid),
        sa.Column("accion", sa.String, nullable=False),
        sa.Column("recurso", sa.String, nullable=False),
        sa.Column("resultado", sa.String, nullable=False),
        sa.Column("servicio", sa.String, nullable=False),
        _now("creado_en"),
    )
    op.execute(
        """
        CREATE FUNCTION auditoria_solo_insercion() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'auditoria es de solo inserción';
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER auditoria_inmutable BEFORE UPDATE OR DELETE OR TRUNCATE ON auditoria "
        "FOR EACH STATEMENT EXECUTE FUNCTION auditoria_solo_insercion()"
    )
