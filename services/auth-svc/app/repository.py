import uuid

from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.pool import NullPool

from app.login import Account
from app.models import Audit, AuthAttempt, LockState, PasswordCredential, Session, User

PING_TIMEOUT_S = 2


def build_repository(url: URL) -> "SqlRepository":
    engine = create_engine(
        url, pool_pre_ping=True, hide_parameters=True, connect_args={"connect_timeout": 3}
    )
    # Conexión propia para la salud: plazos cortos y sin esperar al grupo de las peticiones.
    ping_engine = create_engine(
        url,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={
            "connect_timeout": PING_TIMEOUT_S,
            "options": f"-c statement_timeout={PING_TIMEOUT_S * 1000}",
        },
    )
    return SqlRepository(engine, ping_engine=ping_engine)


class SqlRepository:
    def __init__(self, engine: Engine, *, ping_engine: Engine | None = None) -> None:
        self._engine = engine
        self._ping_engine = ping_engine or engine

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
        with self._ping_engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def _insert(self, row) -> None:
        with OrmSession(self._engine) as db, db.begin():
            db.add(row)
