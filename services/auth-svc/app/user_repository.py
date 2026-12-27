"""Consultas de administración de usuarios. Cada escritura y su auditoría van en una transacción."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from psycopg.errors import UniqueViolation
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from app.models import Audit, LockState, PasswordCredential, Role, Session, User, UserRole

FINISHED_SESSION_STATES = ("EXPIRADA", "REVOCADA")
MAX_OFFSET = 2**63 - 1  # PostgreSQL no admite un OFFSET mayor que bigint


class EmailInUse(Exception):
    pass


@dataclass(frozen=True)
class ManagedUser:
    """Lo que puede ver un administrador: sin hashes, secretos ni estado biométrico."""

    id: uuid.UUID
    email: str
    full_name: str
    role: str
    state: str
    created_at: datetime


def _users():
    return (
        select(
            User.id,
            User.email,
            User.nombre_completo,
            Role.codigo,
            User.estado,
            User.creado_en,
        )
        .join(UserRole, UserRole.usuario_id == User.id)
        .join(Role, Role.id == UserRole.rol_id)
    )


def _find(db: OrmSession, user_id: uuid.UUID) -> ManagedUser | None:
    row = db.execute(_users().where(User.id == user_id)).one_or_none()
    return None if row is None else ManagedUser(*row)


def _lock(db: OrmSession, user_id: uuid.UUID) -> ManagedUser | None:
    """Serializa los cambios concurrentes sobre un usuario hasta el fin de la transacción."""
    db.execute(select(User.id).where(User.id == user_id).with_for_update())
    return _find(db, user_id)


def _assign_role(db: OrmSession, user_id: uuid.UUID, role: str, assigned_by) -> None:
    role_id = db.execute(select(Role.id).where(Role.codigo == role)).scalar_one()
    db.add(UserRole(usuario_id=user_id, rol_id=role_id, asignado_por=assigned_by))


def _revoke_sessions(db: OrmSession, user_id: uuid.UUID, reason: str) -> None:
    db.execute(
        update(Session)
        .where(Session.usuario_id == user_id, Session.estado.not_in(FINISHED_SESSION_STATES))
        .values(estado="REVOCADA", revocada_en=func.now(), motivo_revocacion=reason)
    )


def _audit(db: OrmSession, action: str, user_id: uuid.UUID, actor_id, correlation_id) -> None:
    db.add(
        Audit(
            correlation_id=correlation_id,
            actor_id=actor_id,
            accion=action,
            recurso=f"usuario/{user_id}",
            resultado="OK",
            servicio="auth-svc",
        )
    )


def insert_user(
    db: OrmSession,
    *,
    user_id: uuid.UUID,
    email: str,
    full_name: str,
    role: str,
    password_hash: str,
    assigned_by: uuid.UUID | None = None,
) -> None:
    """Usuario ACTIVO con un rol y una contraseña que debe cambiar."""
    db.add(User(id=user_id, email=email, nombre_completo=full_name, estado="ACTIVO"))
    db.flush()  # sin relaciones ORM que ordenen las inserciones
    db.add(PasswordCredential(usuario_id=user_id, hash=password_hash, debe_cambiar=True))
    db.add(LockState(usuario_id=user_id))
    _assign_role(db, user_id, role, assigned_by)


class UserAdminQueries:
    """Parte de `SqlRepository`; usa `self._engine`."""

    def list_users(self, *, limit: int, offset: int) -> tuple[list[ManagedUser], int]:
        query = _users().order_by(User.email).limit(limit).offset(min(offset, MAX_OFFSET))
        with OrmSession(self._engine) as db:
            total = db.scalar(select(func.count()).select_from(_users().subquery()))
            return [ManagedUser(*row) for row in db.execute(query)], total

    def create_user(
        self, *, email, full_name, role, password_hash, actor_id, correlation_id
    ) -> ManagedUser:
        user_id = uuid.uuid4()
        try:
            with OrmSession(self._engine) as db, db.begin():
                insert_user(
                    db,
                    user_id=user_id,
                    email=email,
                    full_name=full_name,
                    role=role,
                    password_hash=password_hash,
                    assigned_by=actor_id,
                )
                _audit(db, "USUARIO_CREADO", user_id, actor_id, correlation_id)
                db.flush()
                return _find(db, user_id)
        except IntegrityError as error:
            # El único valor único que elige el cliente es el correo (CITEXT).
            if isinstance(error.orig, UniqueViolation):
                raise EmailInUse from None
            raise

    def change_role(
        self, user_id, *, role, actor_id, correlation_id
    ) -> tuple[ManagedUser, bool] | None:
        with OrmSession(self._engine) as db, db.begin():
            user = _lock(db, user_id)
            if user is None:
                return None
            if user.role == role:
                return user, False
            db.execute(delete(UserRole).where(UserRole.usuario_id == user_id))
            _assign_role(db, user_id, role, actor_id)
            _revoke_sessions(db, user_id, "ROL_CAMBIADO")
            _audit(db, "ROL_CAMBIADO", user_id, actor_id, correlation_id)
            db.flush()
            return _find(db, user_id), True

    def deactivate_user(self, user_id, *, actor_id, correlation_id) -> ManagedUser | None:
        with OrmSession(self._engine) as db, db.begin():
            user = _lock(db, user_id)
            if user is None or user.state == "SUSPENDIDO":
                return user
            db.execute(
                update(User)
                .where(User.id == user_id)
                .values(estado="SUSPENDIDO", actualizado_en=func.now())
            )
            _revoke_sessions(db, user_id, "DESACTIVACION")
            _audit(db, "USUARIO_DESACTIVADO", user_id, actor_id, correlation_id)
            return _find(db, user_id)
