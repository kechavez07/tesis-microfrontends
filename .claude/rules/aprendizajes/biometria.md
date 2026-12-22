---
paths:
  - "services/bio-svc/**"
---

# Aprendizajes del rol biometria

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`

- 2026-12-21 · #128 · Fuera de la imagen, las pruebas de fotogramas grandes exigen `OPENCV_IO_MAX_IMAGE_PIXELS=2000000` (lo fija el Dockerfile); sin Docker, las de integración corren con el paquete `pgserver` en un venv fuera del repo.
- 2026-12-21 · #88 · BuildKit omite las etapas que nadie usa: una verificación en una etapa aparte del Dockerfile solo rompe el build si `runtime` hace `COPY --from` de ella.
- 2026-12-21 · #68 · Las pruebas de contrato de `bio-svc` leen `/contracts` (el CI lo monta); un `docker run … make ci` sin ese montaje falla en `test-contract`.
