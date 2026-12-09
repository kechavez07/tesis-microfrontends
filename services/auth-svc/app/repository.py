import uuid

from sqlalchemy import Engine, create_engine, select, text, update
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.pool import NullPool

from app.login import Account
from app.models import (
    Audit,
    AuthAttempt,
    LockState,
    PasswordCredential,
    Session,
    TotpFactor,
    User,
)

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
                PasswordCredential.debe_cambiar,
                LockState.rostro_enrolado,
                LockState.biometria_deshabilitada,
                LockState.fallos_password,
                LockState.cuenta_bloqueada_hasta,
                TotpFactor.activado_en,
            )
            .join(PasswordCredential, PasswordCredential.usuario_id == User.id)
            .outerjoin(LockState, LockState.usuario_id == User.id)
            .outerjoin(TotpFactor, TotpFactor.usuario_id == User.id)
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
            must_change_password=bool(row.debe_cambiar),
            totp_active=row.activado_en is not None,
            failed_passwords=row.fallos_password or 0,
            locked_until=row.cuenta_bloqueada_hasta,
        )

    def register_password_failure(self, user_id, *, limit, lock_for):
        # Una sola sentencia: el bloqueo no depende de leer y luego escribir (sin pérdidas
        # ni dobles bloqueos con intentos concurrentes). El bloqueo vigente no se extiende.
        statement = text(
            """
            INSERT INTO estado_bloqueo (usuario_id, fallos_password, cuenta_bloqueada_hasta)
            VALUES (
                :user_id, 1,
                CASE WHEN 1 >= :limit THEN now() + make_interval(secs => :lock_s) END
            )
            ON CONFLICT (usuario_id) DO UPDATE SET
                fallos_password = estado_bloqueo.fallos_password + 1,
                cuenta_bloqueada_hasta = CASE
                    WHEN estado_bloqueo.fallos_password + 1 >= :limit
                         AND (estado_bloqueo.cuenta_bloqueada_hasta IS NULL
                              OR estado_bloqueo.cuenta_bloqueada_hasta <= now())
                    THEN now() + make_interval(secs => :lock_s)
                    ELSE estado_bloqueo.cuenta_bloqueada_hasta
                END
            RETURNING CASE WHEN cuenta_bloqueada_hasta > now() THEN cuenta_bloqueada_hasta END
            """
        )
        params = {"user_id": user_id, "limit": limit, "lock_s": lock_for.total_seconds()}
        with OrmSession(self._engine) as db, db.begin():
            return db.execute(statement, params).scalar_one()

    def reset_password_failures(self, user_id) -> None:
        with OrmSession(self._engine) as db, db.begin():
            db.execute(
                update(LockState).where(LockState.usuario_id == user_id).values(fallos_password=0)
            )

    def update_password_hash(self, user_id, old_hash, new_hash) -> None:
        # Compara y cambia: si la contraseña cambió entretanto, no se pisa el hash nuevo.
        with OrmSession(self._engine) as db, db.begin():
            db.execute(
                update(PasswordCredential)
                .where(
                    PasswordCredential.usuario_id == user_id, PasswordCredential.hash == old_hash
                )
                .values(hash=new_hash)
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
