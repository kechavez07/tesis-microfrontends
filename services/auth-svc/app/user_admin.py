"""`/admin/usuarios*`, que consume `admin-svc` con un token intercambiado (ADR-0020)."""

import uuid
from collections.abc import Callable
from typing import Annotated, Literal, Protocol

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.passwords import PasswordVerifier, temporary_password
from app.user_repository import EmailInUse, ManagedUser

RoleCode = Literal["ESTUDIANTE", "DOCENTE", "ADMIN"]  # ADR-0022


class UserAdminRepository(Protocol):
    def list_users(self, *, limit: int, offset: int) -> tuple[list[ManagedUser], int]: ...

    def create_user(
        self,
        *,
        email: str,
        full_name: str,
        role: str,
        password_hash: str,
        actor_id: uuid.UUID,
        correlation_id: uuid.UUID,
    ) -> ManagedUser: ...

    def change_role(
        self, user_id: uuid.UUID, *, role: str, actor_id: uuid.UUID, correlation_id: uuid.UUID
    ) -> tuple[ManagedUser, bool] | None: ...

    def deactivate_user(
        self, user_id: uuid.UUID, *, actor_id: uuid.UUID, correlation_id: uuid.UUID
    ) -> ManagedUser | None: ...


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NewUserRequest(_Body):
    email: str = Field(max_length=254, pattern=r"^[^@\s\x00]+@[^@\s\x00]+$")
    nombre_completo: str = Field(min_length=1, max_length=150)
    rol: RoleCode

    @field_validator("email", "nombre_completo")
    @classmethod
    def storable(cls, value: str) -> str:
        # PostgreSQL no admite NUL ni sustitutos sueltos.
        value.encode("utf-8")
        if "\x00" in value:
            raise ValueError("texto no almacenable")
        return value


class RoleRequest(_Body):
    rol: RoleCode


def _view(user: ManagedUser) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "nombre_completo": user.full_name,
        "rol": user.role,
        "estado": user.state,
        "creado_en": user.created_at.isoformat(),
    }


def _not_found() -> HTTPException:
    return HTTPException(404, "no_encontrado")


def build_router(
    repository: UserAdminRepository,
    verifier: PasswordVerifier,
    administrator: Callable[[Request], uuid.UUID],
) -> APIRouter:
    """`administrator` autoriza la petición y devuelve el actor (`sub`)."""
    router = APIRouter(prefix="/admin/usuarios")
    Actor = Annotated[uuid.UUID, Depends(administrator)]

    @router.get("", dependencies=[Depends(administrator)])
    def list_users(
        limite: Annotated[int, Query(ge=1, le=100)] = 20,
        desplazamiento: Annotated[int, Query(ge=0)] = 0,
    ):
        users, total = repository.list_users(limit=limite, offset=desplazamiento)
        return {"elementos": [_view(user) for user in users], "total": total}

    @router.post("", status_code=201)
    def create_user(body: NewUserRequest, request: Request, response: Response, actor_id: Actor):
        # Se devuelve una sola vez; nunca se registra ni se guarda en claro (R11).
        password = temporary_password()
        try:
            user = repository.create_user(
                email=body.email,
                full_name=body.nombre_completo,
                role=body.rol,
                password_hash=verifier.hash(password),
                actor_id=actor_id,
                correlation_id=request.state.correlation_id,
            )
        except EmailInUse:
            raise HTTPException(409, "email_en_uso") from None
        response.headers["Cache-Control"] = "no-store"
        return {"usuario": _view(user), "password_temporal": password}

    @router.put("/{usuario_id}/rol")
    def change_role(usuario_id: uuid.UUID, body: RoleRequest, request: Request, actor_id: Actor):
        result = repository.change_role(
            usuario_id,
            role=body.rol,
            actor_id=actor_id,
            correlation_id=request.state.correlation_id,
        )
        if result is None:
            raise _not_found()
        user, changed = result
        return {"usuario": _view(user), "rol_cambiado": changed}

    @router.post("/{usuario_id}/desactivacion")
    def deactivate_user(usuario_id: uuid.UUID, request: Request, actor_id: Actor):
        user = repository.deactivate_user(
            usuario_id, actor_id=actor_id, correlation_id=request.state.correlation_id
        )
        if user is None:
            raise _not_found()
        return _view(user)

    return router
