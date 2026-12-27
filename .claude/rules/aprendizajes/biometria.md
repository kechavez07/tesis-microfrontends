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
- 2026-12-23 · #88 · Un modelo nuevo entra primero en `licencias-modelos.md` y después en `_APPROVED_SOURCES` de `models_fetch.py`; los pesos no se fijan mientras `cd.yml` publique `bio-svc`.
- 2026-12-25 · #68 · BlazeFace puntúa hasta 0,6 en ruido aleatorio y el Landmarker no le encuentra malla: una prueba sin cara con el modelo real comprueba el rechazo de la captura, no solo el control 1.
- 2026-12-25 · #68 · `tests/load/lib/multipart.js` reconoce los gestos por el texto exacto de `challenges.py`: cambiarlo exige avisar a `qa-aceptacion`.
- 2026-12-26 · #68 · Las etiquetas de un modelo `.tflite` con metadatos se leen con `zipfile` (`labels.txt`): sirve para probar una clase que ninguna imagen sintética puede forzar.
- 2026-12-26 · #68 · `import torch` exige `torch/bin/torch_shm_manager`: al recortar la imagen, ese binario se queda.
- 2026-12-26 · #68 · La suite tarda más de 2 minutos: una prueba que calcula `iat` o `exp` al importar el módulo caduca antes de ejecutarse.
