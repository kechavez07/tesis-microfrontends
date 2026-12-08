import uuid

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session as OrmSession

from app.login import Account
from app.models import Audit, AuthAttempt, LockState, PasswordCredential, Session, User


class SqlRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def find_account(self, email: str) -> Account | None:
        query = (
            select(
                User.id,
                User.estado,
                PasswordCredential.hash,
                LockState.rostro_enrolado,
                LockState.biometria_deshabilitada,
            )
            .join(PasswordCredential, PasswordCredential.usuario_id == User.id)
            .outerjoin(LockState, LockState.usuario_id == User.id)
            .where(User.email == email)  # CITEXT: sin distinguir mayúsculas
        )
        with OrmSession(self._engine) as db:
            row = db.execute(query).one_or_none()
        if row is None:
            return None
        return Account(
            user_id=row.id,
            password_hash=row.hash,
            active=row.estado == "ACTIVO",
            face_enrolled=bool(row.rostro_enrolado),
            biometrics_disabled=bool(row.biometria_deshabilitada),
        )

    def create_session(self, user_id: uuid.UUID, state: str, ip: str) -> uuid.UUID:
        session_id = uuid.uuid4()
        self._insert(Session(id=session_id, usuario_id=user_id, estado=state, ip=ip))
        return session_id

    def record_attempt(self, *, user_id, factor, result, ip, correlation_id) -> None:
        self._insert(
            AuthAttempt(
                usuario_id=user_id,
                factor=factor,
                resultado=result,
                ip=ip,
                correlation_id=correlation_id,
            )
        )

    def record_audit(self, *, correlation_id, action, resource, result) -> None:
        self._insert(
            Audit(
                correlation_id=correlation_id,
                accion=action,
                recurso=resource,
                resultado=result,
                servicio="auth-svc",
            )
        )

    def ping(self) -> None:
        with self._engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def _insert(self, row) -> None:
        with OrmSession(self._engine) as db, db.begin():
            db.add(row)
