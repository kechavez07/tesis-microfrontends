import uuid

from sqlalchemy import Engine, create_engine, func, select, text, update
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.pool import NullPool

from app.login import Account
from app.models import (
    Audit,
    AuthAttempt,
    LockState,
    PasswordCredential,
    Role,
    Session,
    TotpFactor,
    User,
    UserRole,
)
from app.profile import Profile
from app.second_factor import SessionRecord, TotpCompletion, TotpFailure, TotpState
from app.totp_cipher import TotpCipher
from app.user_repository import UserAdminQueries

PING_TIMEOUT_S = 2


def build_repository(url: URL, totp_cipher: TotpCipher | None = None) -> "SqlRepository":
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
    return SqlRepository(engine, ping_engine=ping_engine, totp_cipher=totp_cipher)


class SqlRepository(UserAdminQueries):
    def __init__(
        self,
        engine: Engine,
        *,
        ping_engine: Engine | None = None,
        totp_cipher: TotpCipher | None = None,
    ) -> None:
        self._engine = engine
        self._ping_engine = ping_engine or engine
        self._totp_cipher = totp_cipher

    @property
    def engine(self) -> Engine:
        return self._engine

    def find_account(self, email: str) -> Account | None:
        # CITEXT: sin distinguir mayúsculas
        return self._account(User.email == email)

    def find_account_by_id(self, user_id: uuid.UUID) -> Account | None:
        return self._account(User.id == user_id)

    def _account(self, condition) -> Account | None:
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
            .where(condition)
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

    def find_profile(self, user_id: uuid.UUID) -> Profile | None:
        query = (
            select(User.nombre_completo, LockState.rostro_enrolado)
            .outerjoin(LockState, LockState.usuario_id == User.id)
            .where(User.id == user_id)
        )
        with OrmSession(self._engine) as db:
            row = db.execute(query).one_or_none()
        if row is None:
            return None
        return Profile(row.nombre_completo, bool(row.rostro_enrolado))

    def register_password_failure(self, user_id, *, limit, lock_for):
        # Una sola sentencia: el bloqueo no depende de leer y luego escribir (sin pérdidas
        # ni dobles bloqueos con intentos concurrentes). El bloqueo vigente no se extiende.
        # Al bloquear, el contador vuelve a 0 (ADR-0018): vencido el bloqueo hay `limit`
        # intentos nuevos y un solo fallo cada 15 min no mantiene bloqueada la cuenta.
        statement = text(
            """
            INSERT INTO estado_bloqueo (usuario_id, fallos_password, cuenta_bloqueada_hasta)
            VALUES (
                :user_id,
                CASE WHEN 1 >= :limit THEN 0 ELSE 1 END,
                CASE WHEN 1 >= :limit THEN now() + make_interval(secs => :lock_s) END
            )
            ON CONFLICT (usuario_id) DO UPDATE SET
                fallos_password = CASE
                    WHEN estado_bloqueo.fallos_password + 1 >= :limit
                         AND (estado_bloqueo.cuenta_bloqueada_hasta IS NULL
                              OR estado_bloqueo.cuenta_bloqueada_hasta <= now())
                    THEN 0
                    ELSE estado_bloqueo.fallos_password + 1
                END,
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

    def find_session(self, session_id: uuid.UUID) -> SessionRecord | None:
        query = select(Session.id, Session.usuario_id, Session.estado).where(
            Session.id == session_id
        )
        with OrmSession(self._engine) as db:
            row = db.execute(query).one_or_none()
        return None if row is None else SessionRecord(row.id, row.usuario_id, row.estado)

    def roles(self, user_id: uuid.UUID) -> list[str]:
        query = (
            select(Role.codigo)
            .join(UserRole, UserRole.rol_id == Role.id)
            .where(UserRole.usuario_id == user_id)
            .order_by(Role.id)
        )
        with OrmSession(self._engine) as db:
            return list(db.execute(query).scalars())

    def get_totp(self, user_id: uuid.UUID) -> TotpState | None:
        query = select(
            TotpFactor.secreto_cifrado,
            TotpFactor.key_id,
            TotpFactor.activado_en,
            TotpFactor.ultimo_paso_usado,
        ).where(TotpFactor.usuario_id == user_id)
        with OrmSession(self._engine) as db:
            row = db.execute(query).one_or_none()
        if row is None:
            return None
        if self._totp_cipher is None:
            raise RuntimeError("falta el cifrador del secreto TOTP")
        secret = self._totp_cipher.decrypt(
            bytes(row.secreto_cifrado), user_id=user_id, key_id=row.key_id
        )
        return TotpState(secret, row.activado_en is not None, row.ultimo_paso_usado)

    def register_totp_failure(
        self, user_id, session_id, *, session_limit, account_limit, lock_for
    ) -> TotpFailure:
        # Una sentencia con dos contadores (presesión y cuenta). Al llegar al límite la
        # presesión pasa a REVOCADA y la cuenta se bloquea con el contador a 0, como con la
        # contraseña; el bloqueo vigente no se extiende.
        statement = text(
            """
            WITH s AS (
                UPDATE sesion SET
                    fallos_totp = fallos_totp + 1,
                    estado = CASE
                        WHEN fallos_totp + 1 >= :session_limit
                             AND estado IN ('PENDIENTE_TOTP', 'PENDIENTE_ROSTRO')
                        THEN 'REVOCADA' ELSE estado END,
                    revocada_en = CASE
                        WHEN fallos_totp + 1 >= :session_limit
                             AND estado IN ('PENDIENTE_TOTP', 'PENDIENTE_ROSTRO')
                        THEN now() ELSE revocada_en END,
                    motivo_revocacion = CASE
                        WHEN fallos_totp + 1 >= :session_limit
                             AND estado IN ('PENDIENTE_TOTP', 'PENDIENTE_ROSTRO')
                        THEN 'TOTP_FALLIDO' ELSE motivo_revocacion END
                WHERE id = :session_id
                RETURNING fallos_totp
            ), b AS (
                INSERT INTO estado_bloqueo (usuario_id, fallos_totp, cuenta_bloqueada_hasta)
                VALUES (
                    :user_id,
                    CASE WHEN 1 >= :account_limit THEN 0 ELSE 1 END,
                    CASE WHEN 1 >= :account_limit THEN now() + make_interval(secs => :lock_s) END
                )
                ON CONFLICT (usuario_id) DO UPDATE SET
                    fallos_totp = CASE
                        WHEN estado_bloqueo.fallos_totp + 1 >= :account_limit
                             AND (estado_bloqueo.cuenta_bloqueada_hasta IS NULL
                                  OR estado_bloqueo.cuenta_bloqueada_hasta <= now())
                        THEN 0
                        ELSE estado_bloqueo.fallos_totp + 1
                    END,
                    cuenta_bloqueada_hasta = CASE
                        WHEN estado_bloqueo.fallos_totp + 1 >= :account_limit
                             AND (estado_bloqueo.cuenta_bloqueada_hasta IS NULL
                                  OR estado_bloqueo.cuenta_bloqueada_hasta <= now())
                        THEN now() + make_interval(secs => :lock_s)
                        ELSE estado_bloqueo.cuenta_bloqueada_hasta
                    END
                RETURNING CASE WHEN cuenta_bloqueada_hasta > now()
                               THEN cuenta_bloqueada_hasta END AS locked_until
            )
            SELECT (SELECT fallos_totp FROM s) AS session_failures,
                   (SELECT locked_until FROM b) AS locked_until
            """
        )
        params = {
            "user_id": user_id,
            "session_id": session_id,
            "session_limit": session_limit,
            "account_limit": account_limit,
            "lock_s": lock_for.total_seconds(),
        }
        with OrmSession(self._engine) as db, db.begin():
            row = db.execute(statement, params).one()
        return TotpFailure(row.session_failures or 0, row.locked_until)

    def reset_totp_failures(self, user_id: uuid.UUID) -> None:
        with OrmSession(self._engine) as db, db.begin():
            db.execute(
                update(LockState).where(LockState.usuario_id == user_id).values(fallos_totp=0)
            )

    def complete_totp_success(
        self,
        session_id: uuid.UUID,
        *,
        user_id,
        step: int,
        state: str,
        amr: list[str],
        ip,
        correlation_id,
    ) -> TotpCompletion:
        # Paso, sesión e intento en una sola transacción: se confirman juntos o ninguno
        # (AUT-006): un fallo de la base no quema el código.
        # Solo desde una presesión de segundo factor: una sesión ya revocada no se reabre.
        with OrmSession(self._engine) as db, db.begin():
            if not self._consume_totp_step(db, user_id, step):
                return TotpCompletion.STEP_REJECTED
            result = db.execute(
                update(Session)
                .where(
                    Session.id == session_id,
                    Session.usuario_id == user_id,
                    Session.estado.in_(("PENDIENTE_TOTP", "PENDIENTE_ROSTRO")),
                )
                .values(estado=state, amr=amr)
            )
            completed = result.rowcount == 1
            db.add(
                AuthAttempt(
                    usuario_id=user_id,
                    factor="TOTP",
                    resultado="OK" if completed else "FALLO_CREDENCIAL",
                    ip=ip,
                    correlation_id=correlation_id,
                )
            )
        return TotpCompletion.COMPLETED if completed else TotpCompletion.SESSION_CLOSED

    @staticmethod
    def _consume_totp_step(db: OrmSession, user_id: uuid.UUID, step: int) -> bool:
        # Comparar y cambiar en una sentencia: dos envíos simultáneos del mismo código no
        # pueden aceptarse los dos (AUT-008). Un secreto provisional no acepta pasos, y con
        # la cuenta bloqueada tampoco (AUT-012), comprobado aquí y no solo antes.
        locked = (
            select(LockState.usuario_id)
            .where(
                LockState.usuario_id == TotpFactor.usuario_id,
                LockState.cuenta_bloqueada_hasta > func.now(),
            )
            .exists()
        )
        result = db.execute(
            update(TotpFactor)
            .where(
                TotpFactor.usuario_id == user_id,
                TotpFactor.activado_en.is_not(None),
                (TotpFactor.ultimo_paso_usado.is_(None)) | (TotpFactor.ultimo_paso_usado < step),
                ~locked,
            )
            .values(ultimo_paso_usado=step)
        )
        return result.rowcount == 1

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
