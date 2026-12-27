# bio-svc — enclave biométrico

**Stack:** Python 3.12 + FastAPI + DeepFace (ArcFace, 512-D) + Silent-Face-Anti-Spoofing + `cryptography` (AES-256-GCM) + PostgreSQL (`bio-db`).
**Subagente:** `biometria`. **Contratos:** `contracts/openapi/auth-bio.yaml`, `contracts/token-interno/contrato.md` (`aud=bio-svc`).
**Redes:** solo `net-bio`.

## Responsabilidad
Retos de liveness con nonce, PAD pasivo, verificación del gesto activo, control de calidad, extracción de embedding, comparación 1:1, unicidad 1:N en enrolamiento, cifrado y descifrado de plantillas.

## Reglas estrictas (dato sensible, LOPDP)
- **Ninguna imagen toca disco**: ni archivos temporales, ni logs, ni fixtures en el repo. Procesar desde bytes en memoria (`np.frombuffer` / `cv2.imdecode`).
- Embeddings en claro solo en memoria y durante la petición; sobrescribir/liberar al terminar.
- Respuesta al llamador: solo `{pad_ok, reto_ok, match, puntaje}`. Nunca embeddings, plantillas ni el usuario que coincide en unicidad.
- Nonce: guardar solo `nonce_hash`; consumo atómico `UPDATE … WHERE consumido_en IS NULL AND expira_en > now()`.
- Cifrado: AES-256-GCM, IV aleatorio de 96 bits por plantilla, AAD = `usuario_ref‖version_modelo`, `key_id` versionado; clave desde `/run/secrets/template_key`.
- No comparar vectores de `version_modelo` distintas.
- Solo acepta tokens con `aud=bio-svc`; único cliente: `auth-svc`.
- Pesos de modelos versionados dentro de la imagen Docker (etapa `models` del Dockerfile, verificada con `models/manifest.sha256` por `app/models_fetch.py`), no descargados en tiempo de ejecución. Cada línea del manifiesto es `<sha256>  <ruta>  <url https>`; solo admite las fuentes revisadas en `licencias-modelos.md`. Fija seis pesos (MediaPipe ×3, ArcFace, Silent-Face ×2), que quedan en `/app/models`. La imagen con pesos no se publica en ningún registro: `cd.yml` no la construye y se carga a mano.
- Token interno: valida con la clave pública de `JWT_PUBLIC_KEY_FILE` (no alcanza el JWKS del `bff`).
- Token de supresión (ADR-0019): `typ=supresion+jwt`, clave de `SUPRESION_PUBLIC_KEY_FILE`, solo en `DELETE /plantillas/{usuario_ref}`; el `jti` se gasta en la misma transacción que el borrado (`jti_supresion`).
- **Sin "modo prueba" en el código de producción.** Para las pruebas de aceptación existe la etapa `runtime-ci` del Dockerfile, que copia `tests/fakes/` y arranca su propia factoría (`app.fakes.comparador_prueba:build_app`), que inyecta controles y embedder en `app.main.build_app`; ninguna variable de entorno los elige. Producción usa `runtime`, cargada a mano: el comparador falso nunca llega a producción. Prueba obligatoria: la imagen `runtime` no contiene `app/fakes`.
- Umbral τ configurable (`BIO_UMBRAL_TAU`), calibrado con LFW en FMR 1/10 000 (ADR-0013). Se acepta si distancia coseno ≤ τ (ADR-0021).
- Calibración: `python -m app.calibration <lfw>`, con LFW montado fuera del repo y en solo lectura. Imprime solo cifras agregadas. Las imágenes sin una única cara detectable se excluyen y se cuentan en `imagenes_sin_cara`.

## Modelos y arranque (`app/loader.py`)
- `build_app` carga los tres motores al arrancar (MediaPipe, PyTorch y TensorFlow) y hace una inferencia de cada modelo. Si algo falla, el proceso no arranca. Lo que no se inyecta se carga; `runtime-ci` inyecta todo y no importa TensorFlow ni PyTorch.
- El `runtime` ejecuta `python -m app.loader` sin red y como el usuario 10001 al construirse.
- **Un hilo por biblioteca** (`OMP_NUM_THREADS` y `TF_NUM_*_THREADS`): con los hilos por defecto, el PAD de una captura tardaba 7,7 s en vez de 1,5 s con 2 CPU.
- **Plazo de 8 s de `auth-svc` (#68):** con 1 captura, unos 2 s; con 4 simultáneas, entre 6,6 y 8,3 s según la ejecución. Las tareas de MediaPipe comparten un candado. No cambies el diseño sin decisión de la persona.
- **torch 2.15.0:** subir de 2.15 exige convertir los pesos de Silent-Face. Usan el formato antiguo de `torch.save` y 2.16 ya no los lee con `weights_only=True`. Nunca `weights_only=False`: la salida es convertirlos en la etapa `models`, tras verificar su SHA-256 y sin red, a un formato sin pickle.
- `requirements-models.txt` y `requirements-torch.txt` van con `pip install --no-deps`. `pip check` señala `tensorflow`, `libclang`, `sympy`, `networkx` y dependencias de `deepface` sin usar: es esperado.
- **PAD (control 5):** pasa si la media de la probabilidad de «real», sobre los dos modelos y todos los fotogramas, llega a `BIO_UMBRAL_PAD` (0,5, sin calibrar). Silent-Face se entrenó con cajas de RetinaFace y aquí usa las de MediaPipe. Su código está copiado en `app/silent_face/` con licencia y aviso.
- **ArcFace (control 6, `app/arcface.py`):** la cara se lleva a 112×112 con una transformación de semejanza (giro, una sola escala y traslación, por mínimos cuadrados) desde los ojos, la nariz y la boca de BlazeFace a las posiciones de referencia; entra en **RGB** como `(x − 127,5) / 128`. Sin los cuatro puntos finitos, o si no hay transformación, falla cerrado. Enrolamiento, verificación y `app.calibration` usan la misma función.
  - Posiciones: `arcface_dst` de [InsightFace](https://github.com/deepinsight/insightface) (`python-package/insightface/utils/face_align.py`, commit `c183a873`), con las dos comisuras promediadas. Su README declara el código bajo MIT; el repositorio no trae archivo `LICENSE` en la raíz. Solo se copian las coordenadas, ningún modelo de InsightFace (esos son solo para investigación no comercial).
  - **No es la entrada de `DeepFace.represent`** (recorte de la caja, BGR en [0, 1]): con ella, en 300 fotos públicas el 10 % de los pares distintos que pasaban los controles quedaba bajo τ; con la actual, el 1,4 % (#68). ADR-0017 debe recoger el cambio antes de fusionar.
  - `version_modelo` es `arcface-deepface-0.0.99-plantilla-rgb`. Una plantilla de otra versión no se compara: la verificación da `match: false` y hay que volver a enrolar.
  - **τ = 0,68 es provisional** y era el de la entrada anterior. Falta calibrarlo con identidades (#73).

## Controles 1 a 4 (MediaPipe, `app/mediapipe_controls.py`)
Cada fotograma se procesa una vez: la caja del control 1 la reutiliza el 5 y la lectura del 3 la reutiliza el 4.

| Variable | Valor | Qué mide | Evidencia |
|---|---|---|---|
| `BIO_UMBRAL_CARA` | 0,5 | confianza de una cara | spike #87; en ruido aleatorio el detector llega a 0,6 |
| `BIO_UMBRAL_CELULAR` | 0,5 | confianza de `cell phone` | spike #87: 6 de 10 móviles; muestra pequeña |
| `BIO_UMBRAL_GIRO_GRADOS` | 20 | cambio de yaw desde el primer fotograma | **sin medir en webcam**; solo el signo |
| `BIO_UMBRAL_PARPADEO` | 0,4 | ojo cerrado, ambos ojos | fotos sueltas; **sin medir en secuencias** |
| `BIO_UMBRAL_PARPADEO_SUBIDA` | 0,2 | subida del ojo cerrado desde el primer fotograma | **sin medir** |
| `BIO_UMBRAL_SONRISA` | 0,4 | subida de la sonrisa desde el primer fotograma | **sin medir** |

- **El control 3 no detecta mascarilla ni gafas de sol:** solo exige landmarks de la cara ([BIO-032], ADR-0017). No lo presentes como detección de oclusión; el identificador `no_occlusion` se conserva por el contrato.
- Gestos: en el orden pedido, cada uno en un fotograma posterior. El primero es la referencia neutra.
- El parpadeo exige cruzar `BIO_UMBRAL_PARPADEO` **y** subir al menos `BIO_UMBRAL_PARPADEO_SUBIDA`.
- Un valor no finito (NaN o infinito) en lo que lee un control hace fallar ese control.
- `mp.Image` guarda una copia nativa de cada fotograma, de solo lectura: se libera con el objeto **sin sobrescribirse**. Solo se borra la copia NumPy del adaptador.
- Los falsos rechazos por fotograma se acumulan en 15: hay que medirlos antes de reportar resultados.
- `mediapipe` va en `requirements-nodeps.txt` (`pip install --no-deps`) para no traer un segundo OpenCV; `pip check` lo señala y es esperado.
- La etapa `test` lleva los pesos: no se publica ni se guarda en una caché compartida.

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… -v "$PWD/../../contracts:/contracts:ro" t make ci`.
`make test-contract` lee `contracts/openapi/auth-bio.yaml`; sin `/contracts` montado, falla.

Ciclo TDD rápido (local): `python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt && pip install --no-deps -r requirements-nodeps.txt` y luego `pytest tests/unit -x`. `test_mediapipe_models.py` necesita los pesos en `models/` y `libgles2`/`libegl1`: fuera de la imagen, deselecciónalo.

## Configuración de base de datos
Lee `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` y la contraseña de `DB_PASSWORD_FILE` (en el CI llegan también `DB_PASSWORD` y `DATABASE_URL`). Lo mismo para la app y para su migración (`<svc>-migrate`). Nunca un valor por defecto.

## Tests
Usar imágenes **sintéticas generadas en el test** (arrays de NumPy) o un dataset externo montado fuera del repo con licencia documentada. Obligatorios: nonce reutilizado/expirado/ajeno rechazado · AAD alterado → descifrado falla · respuesta sin embedding · ningún archivo escrito durante la verificación.
