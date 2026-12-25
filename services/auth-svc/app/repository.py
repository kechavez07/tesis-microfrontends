import contextlib
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Engine, create_engine, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.pool import NullPool

from app.consent import Revocation
from app.login import Account
from app.models import (
    Audit,
    AuthAttempt,
    BiometricConsent,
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
FINISHED_SESSION_STATES = ("EXPIRADA", "REVOCADA")
CONSENT_PURPOSE = "AUTENTICACION"


class _Rollback(Exception):
    """Deshace la transacción en curso sin ser un error (el resultado lo decide quien captura)."""


def _consent_active(user_id_column):
    """Hay un consentimiento biométrico sin `revocado_en` (D10)."""
    return (
        select(BiometricConsent.id)
        .where(
            BiometricConsent.usuario_id == user_id_column, BiometricConsent.revocado_en.is_(None)
        )
        .exists()
    )


def _account_locked(user_id_column):
    """`cuenta_bloqueada_hasta > now()`: se comprueba en la propia sentencia que escribe."""
    return (
        select(LockState.usuario_id)
        .where(
            LockState.usuario_id == user_id_column, LockState.cuenta_bloqueada_hasta > func.now()
        )
        .exists()
    )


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
                User.email,
                _consent_active(User.id).label("consent_active"),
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
            email=row.email,
            consent_active=bool(row.consent_active),
        )

    def find_profile(self, user_id: uuid.UUID) -> Profile | None:
        query = (
            select(
                User.nombre_completo,
                LockState.rostro_enrolado,
                _consent_active(User.id).label("consent_active"),
            )
            .outerjoin(LockState, LockState.usuario_id == User.id)
            .where(User.id == user_id)
        )
        with OrmSession(self._engine) as db:
            row = db.execute(query).one_or_none()
        if row is None:
            return None
        return Profile(row.nombre_completo, bool(row.rostro_enrolado), bool(row.consent_active))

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
        self, user_id, session_id, *, session_limit, account_limit, lock_for, ip, correlation_id
    ) -> TotpFailure:
        # Una sentencia con dos contadores (presesión y cuenta). Al llegar al límite la
        # presesión pasa a REVOCADA y la cuenta se bloquea con el contador a 0, como con la
        # contraseña; el bloqueo vigente no se extiende. El intento se inserta en la misma
        # transacción (#204): un fallo que no deja traza tampoco cuenta.
        statement = text(
            """
            WITH s AS (
                UPDATE sesion SET
                    fallos_totp = fallos_totp + 1,
                    estado = CASE
                        WHEN fallos_totp + 1 >= :session_limit
                             AND estado IN ('PENDIENTE_TOTP', 'PENDIENTE_ROSTRO',
                                            'PENDIENTE_CONFIG_TOTP')
                        THEN 'REVOCADA' ELSE estado END,
                    revocada_en = CASE
                        WHEN fallos_totp + 1 >= :session_limit
                             AND estado IN ('PENDIENTE_TOTP', 'PENDIENTE_ROSTRO',
                                            'PENDIENTE_CONFIG_TOTP')
                        THEN now() ELSE revocada_en END,
                    motivo_revocacion = CASE
                        WHEN fallos_totp + 1 >= :session_limit
                             AND estado IN ('PENDIENTE_TOTP', 'PENDIENTE_ROSTRO',
                                            'PENDIENTE_CONFIG_TOTP')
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
            db.add(
                AuthAttempt(
                    usuario_id=user_id,
                    factor="TOTP",
                    resultado="BLOQUEADO" if row.locked_until is not None else "FALLO_CREDENCIAL",
                    ip=ip,
                    correlation_id=correlation_id,
                )
            )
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
        result = db.execute(
            update(TotpFactor)
            .where(
                TotpFactor.usuario_id == user_id,
                TotpFactor.activado_en.is_not(None),
                (TotpFactor.ultimo_paso_usado.is_(None)) | (TotpFactor.ultimo_paso_usado < step),
                ~_account_locked(TotpFactor.usuario_id),
            )
            .values(ultimo_paso_usado=step)
        )
        return result.rowcount == 1

    def complete_password_change(
        self, user_id, session_id, *, old_hash, new_hash, next_state
    ) -> bool:
        # Una transacción: el hash, la sesión y la revocación de las demás se confirman juntos.
        # Compara y cambia (si el hash cambió entretanto no se pisa) y, con la cuenta bloqueada
        # desde otra presesión, tampoco cambia aunque la actual fuera correcta (AUT-018).
        try:
            with OrmSession(self._engine) as db, db.begin():
                changed = db.execute(
                    update(PasswordCredential)
                    .where(
                        PasswordCredential.usuario_id == user_id,
                        PasswordCredential.hash == old_hash,
                        ~_account_locked(PasswordCredential.usuario_id),
                    )
                    .values(hash=new_hash, debe_cambiar=False, cambiado_en=func.now())
                )
                if changed.rowcount != 1:
                    raise _Rollback
                moved = db.execute(
                    update(Session)
                    .where(
                        Session.id == session_id,
                        Session.usuario_id == user_id,
                        Session.estado == "PENDIENTE_CAMBIO_PASSWORD",
                    )
                    .values(estado=next_state)
                )
                if moved.rowcount != 1:
                    raise _Rollback  # deshace también el hash
                db.execute(
                    update(LockState)
                    .where(LockState.usuario_id == user_id)
                    .values(fallos_password=0)
                )
                db.execute(
                    update(Session)
                    .where(
                        Session.usuario_id == user_id,
                        Session.id != session_id,
                        Session.estado.not_in(FINISHED_SESSION_STATES),
                    )
                    .values(
                        estado="REVOCADA",
                        revocada_en=func.now(),
                        motivo_revocacion="CAMBIO_PASSWORD",
                    )
                )
        except _Rollback:
            return False
        return True

    def revoke_session(self, user_id, session_id, *, reason: str) -> bool:
        """`False` si no existe o es ajena. Una ya revocada conserva su fecha y su motivo."""
        own = (Session.id == session_id, Session.usuario_id == user_id)
        with OrmSession(self._engine) as db, db.begin():
            revoked = db.execute(
                update(Session)
                .where(*own, Session.estado != "REVOCADA")
                .values(estado="REVOCADA", revocada_en=func.now(), motivo_revocacion=reason)
            )
            if revoked.rowcount == 1:
                return True
            return db.execute(select(Session.id).where(*own)).first() is not None

    def replace_provisional_totp(self, user_id: uuid.UUID, key: bytes) -> bool:
        if self._totp_cipher is None:
            raise RuntimeError("falta el cifrador del secreto TOTP")
        blob = self._totp_cipher.encrypt(key, user_id=user_id)
        statement = (
            pg_insert(TotpFactor)
            .values(
                id=uuid.uuid4(),
                usuario_id=user_id,
                secreto_cifrado=blob,
                key_id=self._totp_cipher.key_id,
            )
            .on_conflict_do_update(
                index_elements=[TotpFactor.usuario_id],
                set_={
                    "secreto_cifrado": blob,
                    "key_id": self._totp_cipher.key_id,
                    "ultimo_paso_usado": None,
                },
                where=TotpFactor.activado_en.is_(None),  # un secreto activo nunca se sustituye
            )
            .returning(TotpFactor.id)
        )
        with OrmSession(self._engine) as db, db.begin():
            # Sin fila devuelta no se escribió nada: el factor ya estaba activado.
            return db.execute(statement).first() is not None

    def activate_totp(
        self, session_id, *, user_id, step: int, ip, correlation_id
    ) -> TotpCompletion:
        # Una transacción: la sesión, el paso y el intento se confirman juntos o ninguno.
        try:
            with OrmSession(self._engine) as db, db.begin():
                moved = db.execute(
                    update(Session)
                    .where(
                        Session.id == session_id,
                        Session.usuario_id == user_id,
                        Session.estado == "PENDIENTE_CONFIG_TOTP",
                    )
                    .values(estado="PENDIENTE_ENROLAMIENTO", amr=["pwd", "otp"])
                )
                if moved.rowcount != 1:
                    return TotpCompletion.SESSION_CLOSED  # no se escribió nada
                activated = db.execute(
                    update(TotpFactor)
                    .where(
                        TotpFactor.usuario_id == user_id,
                        TotpFactor.activado_en.is_(None),
                        ~_account_locked(TotpFactor.usuario_id),
                    )
                    .values(activado_en=func.now(), ultimo_paso_usado=step)
                )
                if activated.rowcount != 1:
                    raise _Rollback  # ya activado o cuenta bloqueada: la sesión no se mueve
                db.add(
                    AuthAttempt(
                        usuario_id=user_id,
                        factor="TOTP",
                        resultado="OK",
                        ip=ip,
                        correlation_id=correlation_id,
                    )
                )
        except _Rollback:
            return TotpCompletion.STEP_REJECTED
        return TotpCompletion.COMPLETED

    def grant_consent(self, user_id, *, version, ip, evidence_hash, granted_at) -> None:
        statement = (
            pg_insert(BiometricConsent)
            .values(
                id=uuid.uuid4(),
                usuario_id=user_id,
                version_texto=version,
                finalidad=CONSENT_PURPOSE,
                otorgado_en=granted_at,
                ip=ip,
                evidencia_hash=evidence_hash,
            )
            # Con un consentimiento vigente no se inserta otro (índice único parcial).
            .on_conflict_do_nothing(
                index_elements=[BiometricConsent.usuario_id],
                index_where=BiometricConsent.revocado_en.is_(None),
            )
        )
        with OrmSession(self._engine) as db, db.begin():
            db.execute(statement)

    def revoke_consent(self, user_id, *, correlation_id) -> Revocation:
        with OrmSession(self._engine) as db, db.begin():
            # Primero el bloqueo: un enrolamiento en curso retiene la fila (`hold_consent`).
            # `revocado_en` se toma después, con `clock_timestamp()` y no con `now()` (la hora
            # de inicio de la transacción), para que quede detrás de la plantilla recién creada.
            db.execute(
                select(BiometricConsent.id)
                .where(
                    BiometricConsent.usuario_id == user_id, BiometricConsent.revocado_en.is_(None)
                )
                .with_for_update()
            )
            db.execute(
                update(BiometricConsent)
                .where(
                    BiometricConsent.usuario_id == user_id, BiometricConsent.revocado_en.is_(None)
                )
                .values(revocado_en=func.clock_timestamp())
            )
            revoked_at, pending = db.execute(
                select(
                    func.max(BiometricConsent.revocado_en),
                    func.bool_or(BiometricConsent.suprimida_en.is_(None)),
                ).where(BiometricConsent.usuario_id == user_id)
            ).one()
            if revoked_at is None:  # enrolado antes de existir el consentimiento: nada que marcar
                revoked_at, pending = db.scalar(select(func.now())), True
            db.execute(
                pg_insert(LockState)
                .values(usuario_id=user_id, rostro_enrolado=False)
                .on_conflict_do_update(
                    index_elements=[LockState.usuario_id], set_={"rostro_enrolado": False}
                )
            )
            db.execute(
                update(Session)
                .where(
                    Session.usuario_id == user_id,
                    Session.estado.not_in(FINISHED_SESSION_STATES),
                )
                .values(
                    estado="REVOCADA",
                    revocada_en=func.now(),
                    motivo_revocacion="REVOCACION_CONSENTIMIENTO",
                )
            )
            db.add(self._audit(correlation_id, user_id, "REVOCACION_CONSENTIMIENTO"))
        return Revocation(revoked_at=revoked_at, deletion_pending=bool(pending))

    def mark_template_deleted(self, user_id, *, revoked_at: datetime, correlation_id) -> None:
        with OrmSession(self._engine) as db, db.begin():
            self._mark_deleted(db, user_id, revoked_at, correlation_id)

    def _mark_deleted(self, db, user_id, revoked_at: datetime, correlation_id) -> None:
        marked = db.scalars(
            update(BiometricConsent)
            .where(
                BiometricConsent.usuario_id == user_id,
                BiometricConsent.revocado_en <= revoked_at,
                BiometricConsent.suprimida_en.is_(None),
            )
            .values(suprimida_en=func.now())
            .returning(BiometricConsent.id)
        ).all()
        # La ruta de revocación y la tarea pueden confirmar la misma supresión: solo audita
        # quien marca. Sin ninguna fila de consentimiento no hay marca, pero sí auditoría.
        if marked or not db.scalar(
            select(
                select(BiometricConsent.id).where(BiometricConsent.usuario_id == user_id).exists()
            )
        ):
            db.add(self._audit(correlation_id, user_id, "SUPRESION_PLANTILLA"))

    def face_lock_seconds(self, user_id: uuid.UUID) -> int | None:
        remaining = func.ceil(func.extract("epoch", LockState.bloqueado_hasta - func.now()))
        query = select(remaining).where(
            LockState.usuario_id == user_id, LockState.bloqueado_hasta > func.now()
        )
        with OrmSession(self._engine) as db:
            seconds = db.scalar(query)
        return None if seconds is None else max(1, int(seconds))

    def register_face_failure(
        self,
        user_id,
        *,
        result: str,
        score: float | None,
        consecutive_limit: int,
        accumulated_limit: int,
        lock_for,
        ip,
        correlation_id,
    ) -> bool:
        # La fila queda bloqueada mientras se cuenta: dos fallos simultáneos no se pisan.
        with OrmSession(self._engine) as db, db.begin():
            db.execute(
                pg_insert(LockState)
                .values(usuario_id=user_id)
                .on_conflict_do_nothing(index_elements=[LockState.usuario_id])
            )
            state = db.execute(
                select(LockState).where(LockState.usuario_id == user_id).with_for_update()
            ).scalar_one()
            state.fallos_rostro_acumulados += 1
            state.fallos_rostro_consecutivos += 1
            if state.fallos_rostro_consecutivos >= consecutive_limit:
                state.fallos_rostro_consecutivos = 0  # como con la contraseña (ADR-0018)
                state.bloqueado_hasta = func.now() + lock_for
            disabled = state.fallos_rostro_acumulados >= accumulated_limit
            if disabled and not state.biometria_deshabilitada:
                state.biometria_deshabilitada = True
                db.add(self._audit(correlation_id, user_id, "BIOMETRIA_DESHABILITADA"))
            db.add(self._face_attempt(user_id, result, score, ip, correlation_id))
        return disabled

    def complete_face_success(
        self, session_id, *, user_id, amr: list[str], score: float | None, ip, correlation_id
    ) -> bool:
        blocked = (
            select(LockState.usuario_id)
            .where(
                LockState.usuario_id == user_id,
                (LockState.bloqueado_hasta > func.now())
                | LockState.biometria_deshabilitada
                | (LockState.cuenta_bloqueada_hasta > func.now()),
            )
            .exists()
        )
        with OrmSession(self._engine) as db, db.begin():
            moved = db.execute(
                update(Session)
                .where(
                    Session.id == session_id,
                    Session.usuario_id == user_id,
                    Session.estado == "PENDIENTE_ROSTRO",
                    _consent_active(Session.usuario_id),
                    ~blocked,
                )
                .values(estado="ACTIVA", amr=amr)
            )
            if moved.rowcount != 1:
                return False
            db.execute(
                update(LockState)
                .where(LockState.usuario_id == user_id)
                .values(fallos_rostro_consecutivos=0)
            )
            db.add(self._face_attempt(user_id, "OK", score, ip, correlation_id))
        return True

    @staticmethod
    def _face_attempt(user_id, result, score, ip, correlation_id) -> AuthAttempt:
        return AuthAttempt(
            usuario_id=user_id,
            factor="FACE",
            resultado=result,
            puntaje_match=None if score is None else round(Decimal(str(score)), 4),
            ip=ip,
            correlation_id=correlation_id,
        )

    def pending_deletion_before(self, user_id: uuid.UUID) -> datetime | None:
        query = select(func.max(BiometricConsent.revocado_en)).where(
            BiometricConsent.usuario_id == user_id, *self._pending_deletion()
        )
        with OrmSession(self._engine) as db:
            return db.scalar(query)

    @contextlib.contextmanager
    def hold_consent(self, user_id: uuid.UUID):
        query = (
            select(BiometricConsent.id)
            .where(BiometricConsent.usuario_id == user_id, BiometricConsent.revocado_en.is_(None))
            .with_for_update(read=True)
        )
        with OrmSession(self._engine) as db, db.begin():
            yield db.scalar(query) is not None

    def complete_enrollment(self, session_id, *, user_id, correlation_id) -> bool:
        with OrmSession(self._engine) as db, db.begin():
            moved = db.execute(
                update(Session)
                .where(
                    Session.id == session_id,
                    Session.usuario_id == user_id,
                    Session.estado.in_(("PENDIENTE_ENROLAMIENTO", "ACTIVA")),
                    _consent_active(Session.usuario_id),
                )
                .values(estado="ACTIVA")
            )
            if moved.rowcount != 1:
                return False
            db.execute(
                pg_insert(LockState)
                .values(usuario_id=user_id, rostro_enrolado=True)
                .on_conflict_do_update(
                    index_elements=[LockState.usuario_id], set_={"rostro_enrolado": True}
                )
            )
            db.add(self._audit(correlation_id, user_id, "ENROLAMIENTO_OK"))
        return True

    def pending_deletions(self) -> list[uuid.UUID]:
        with OrmSession(self._engine) as db:
            return list(
                db.scalars(
                    select(BiometricConsent.usuario_id).where(*self._pending_deletion()).distinct()
                )
            )

    def complete_pending_deletion(self, user_id, attempt, *, correlation_id) -> None:
        with OrmSession(self._engine) as db, db.begin():
            # Las filas quedan bloqueadas mientras dura la llamada a `bio-svc` (plazo corto).
            revoked = db.scalars(
                select(BiometricConsent.revocado_en)
                .where(BiometricConsent.usuario_id == user_id, *self._pending_deletion())
                .with_for_update(skip_locked=True)
            ).all()
            if revoked and attempt(max(revoked)):
                self._mark_deleted(db, user_id, max(revoked), correlation_id)

    @staticmethod
    def _pending_deletion():
        return (BiometricConsent.revocado_en.is_not(None), BiometricConsent.suprimida_en.is_(None))

    @staticmethod
    def _audit(correlation_id, user_id, action: str) -> Audit:
        """Sin datos biométricos ni tokens: solo quién, qué y sobre quién (R8, R11)."""
        return Audit(
            correlation_id=correlation_id,
            actor_id=user_id,
            accion=action,
            recurso=f"usuario/{user_id}",
            resultado="OK",
            servicio="auth-svc",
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
