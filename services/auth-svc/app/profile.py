"""Perfil que el `bff` guarda en `sess:*` al activar la sesión (`GET /perfil`)."""

import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Profile:
    full_name: str
    face_enrolled: bool

    @property
    def enrollment_required(self) -> bool:
        # INTERIM: solo mira el rostro. El contrato exige además consentimiento vigente.
        # TODO(#70/#103): sumar esa condición cuando exista `consentimiento_biometrico`.
        return not self.face_enrolled


class ProfileRepository(Protocol):
    def find_profile(self, user_id: uuid.UUID) -> Profile | None: ...
