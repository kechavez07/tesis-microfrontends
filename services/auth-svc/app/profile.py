"""Perfil que el `bff` guarda en `sess:*` al activar la sesión (`GET /perfil`)."""

import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Profile:
    full_name: str
    face_enrolled: bool
    consent_active: bool

    @property
    def enrollment_required(self) -> bool:
        # `biometria_deshabilitada` no cuenta (contrato, `GET /perfil`).
        return not (self.face_enrolled and self.consent_active)


class ProfileRepository(Protocol):
    def find_profile(self, user_id: uuid.UUID) -> Profile | None: ...
