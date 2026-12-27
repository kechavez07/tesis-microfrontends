"""Tablas de `auth-db` que usa el primer factor (diagrama 6)."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, ENUM, INET
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

USER_STATES = ("ACTIVO", "SUSPENDIDO", "BLOQUEADO")
SESSION_STATES = (
    "PENDIENTE_ROSTRO",
    "PENDIENTE_TOTP",
    "PENDIENTE_CAMBIO_PASSWORD",
    "PENDIENTE_CONFIG_TOTP",
    "PENDIENTE_ENROLAMIENTO",
    "ACTIVA",
    "EXPIRADA",
    "REVOCADA",
)
FACTORS = ("PASSWORD", "FACE", "TOTP")
RESULTS = ("OK", "FALLO_CREDENCIAL", "FALLO_MATCH", "FALLO_PAD", "NONCE_INVALIDO", "BLOQUEADO")


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class User(Base):
    __tablename__ = "usuario"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    nombre_completo: Mapped[str] = mapped_column(String(150))
    estado: Mapped[str] = mapped_column(ENUM(*USER_STATES, name="usuario_estado"))
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(server_default=func.now())


class PasswordCredential(Base):
    __tablename__ = "credencial_password"

    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    hash: Mapped[str] = mapped_column(Text)
    cambiado_en: Mapped[datetime] = mapped_column(server_default=func.now())
    debe_cambiar: Mapped[bool] = mapped_column(server_default=text("false"))


ROLE_CODES = ("ESTUDIANTE", "DOCENTE", "ADMIN", "BIBLIOTECARIO")


class Role(Base):
    __tablename__ = "rol"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    codigo: Mapped[str] = mapped_column(ENUM(*ROLE_CODES, name="rol_codigo"), unique=True)
    descripcion: Mapped[str | None] = mapped_column(Text)


class UserRole(Base):
    __tablename__ = "usuario_rol"

    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    rol_id: Mapped[int] = mapped_column(ForeignKey("rol.id"), primary_key=True)
    asignado_por: Mapped[uuid.UUID | None]
    asignado_en: Mapped[datetime] = mapped_column(server_default=func.now())


class TotpFactor(Base):
    __tablename__ = "factor_totp"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"), unique=True)
    secreto_cifrado: Mapped[bytes] = mapped_column(LargeBinary)
    key_id: Mapped[str] = mapped_column(String)
    activado_en: Mapped[datetime | None]
    ultimo_paso_usado: Mapped[int | None] = mapped_column(BigInteger)


class LockState(Base):
    __tablename__ = "estado_bloqueo"

    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    fallos_password: Mapped[int] = mapped_column(server_default=text("0"))
    fallos_rostro_consecutivos: Mapped[int] = mapped_column(server_default=text("0"))
    fallos_rostro_acumulados: Mapped[int] = mapped_column(server_default=text("0"))
    fallos_totp: Mapped[int] = mapped_column(server_default=text("0"))
    bloqueado_hasta: Mapped[datetime | None]
    cuenta_bloqueada_hasta: Mapped[datetime | None]
    biometria_deshabilitada: Mapped[bool] = mapped_column(server_default=text("false"))
    rostro_enrolado: Mapped[bool] = mapped_column(server_default=text("false"))


class Session(Base):
    __tablename__ = "sesion"
    __table_args__ = (Index("ix_sesion_usuario_estado", "usuario_id", "estado"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"))
    sid_hash: Mapped[str | None] = mapped_column(String(64))
    estado: Mapped[str] = mapped_column(ENUM(*SESSION_STATES, name="sesion_estado"))
    amr: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    ip: Mapped[str] = mapped_column(INET)
    user_agent_hash: Mapped[str | None] = mapped_column(String(64))
    creada_en: Mapped[datetime] = mapped_column(server_default=func.now())
    ultima_actividad: Mapped[datetime] = mapped_column(server_default=func.now())
    expira_absoluta: Mapped[datetime | None]
    revocada_en: Mapped[datetime | None]
    motivo_revocacion: Mapped[str | None] = mapped_column(String)
    fallos_totp: Mapped[int] = mapped_column(server_default=text("0"))


class AuthAttempt(Base):
    __tablename__ = "intento_autenticacion"
    __table_args__ = (Index("ix_intento_usuario_creado", "usuario_id", "creado_en"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuario.id"))
    factor: Mapped[str] = mapped_column(ENUM(*FACTORS, name="factor_autenticacion"))
    resultado: Mapped[str] = mapped_column(ENUM(*RESULTS, name="resultado_intento"))
    puntaje_match: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    ip: Mapped[str] = mapped_column(INET)
    correlation_id: Mapped[uuid.UUID]
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now())


class BiometricConsent(Base):
    """Histórico de versiones (1:N); como máximo uno vigente (`revocado_en` nulo) por usuario."""

    __tablename__ = "consentimiento_biometrico"
    __table_args__ = (
        CheckConstraint(
            "suprimida_en IS NULL OR revocado_en IS NOT NULL",
            name="ck_consentimiento_supresion_tras_revocacion",
        ),
        Index("ix_consentimiento_usuario_otorgado", "usuario_id", "otorgado_en"),
        Index(
            "ux_consentimiento_vigente",
            "usuario_id",
            unique=True,
            postgresql_where=text("revocado_en IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"))
    version_texto: Mapped[str] = mapped_column(String(32))
    finalidad: Mapped[str] = mapped_column(Text)
    otorgado_en: Mapped[datetime] = mapped_column(server_default=func.now())
    revocado_en: Mapped[datetime | None]
    suprimida_en: Mapped[datetime | None]
    ip: Mapped[str] = mapped_column(INET)
    evidencia_hash: Mapped[str] = mapped_column(CHAR(64))


class Audit(Base):
    """Solo inserción: un disparador de la base rechaza UPDATE, DELETE y TRUNCATE."""

    __tablename__ = "auditoria"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    correlation_id: Mapped[uuid.UUID]
    actor_id: Mapped[uuid.UUID | None]
    accion: Mapped[str] = mapped_column(String)
    recurso: Mapped[str] = mapped_column(String)
    resultado: Mapped[str] = mapped_column(String)
    servicio: Mapped[str] = mapped_column(String)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now())
