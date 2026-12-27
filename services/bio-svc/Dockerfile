# syntax=docker/dockerfile:1.7
FROM python:3.12.16-slim AS deps
WORKDIR /app
# El tope de píxeles impide que un JPEG diminuto se expanda al decodificarlo: 2 MP son 6 MB por
# fotograma y unos 90 MB por petición de 15. Una captura 1920x1080 (2,07 MP) lo supera.
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1 OPENCV_IO_MAX_IMAGE_PIXELS=2000000
# `mediapipe` importa matplotlib, que necesita una carpeta de caché: la raíz es de solo lectura.
ENV MPLCONFIGDIR=/tmp/matplotlib
# DeepFace busca el peso en `$DEEPFACE_HOME/.deepface/weights`; si no está, lo descargaría.
ENV DEEPFACE_HOME=/app/models/deepface TF_USE_LEGACY_KERAS=1
# Bibliotecas que carga la parte nativa de MediaPipe.
RUN apt-get update && apt-get install -y --no-install-recommends libegl1 libgles2 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements-dev.txt requirements-nodeps.txt requirements-models.txt requirements-torch.txt ./
# En la misma capa se borran las cabeceras, las pruebas y los binarios de compilación que traen
# TensorFlow y PyTorch: el servicio solo ejecuta modelos.
# La caché de pip es un montaje de construcción: conserva lo descargado si la red corta la
# construcción y no queda en ninguna capa.
RUN --mount=type=cache,target=/root/.cache/pip \
    unset PIP_NO_CACHE_DIR \
 && pip install -r requirements.txt \
 && pip install --no-deps -r requirements-nodeps.txt -r requirements-models.txt \
 && pip install --no-deps --index-url https://download.pytorch.org/whl/cpu -r requirements-torch.txt \
 && site="$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')" \
 && rm -rf "$site/tensorflow/include" "$site/torch/include" "$site/torch/test" \
 && find "$site/torch/bin" -mindepth 1 -maxdepth 1 ! -name torch_shm_manager -exec rm -rf {} +
# Un hilo de cálculo por biblioteca: ven todas las CPU del host, no las 2 del contenedor, y compiten
# entre sí. Medido en #68: el PAD de una captura pasa de 7,7 s a 1,5 s.
ENV OMP_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1

# Pesos verificados contra models/manifest.sha256: un hash distinto rompe la construcción (R15).
# La imagen lleva los pesos, así que no se publica en ningún registro (licencias-modelos.md).
FROM deps AS models
COPY app/models_fetch.py ./
COPY models/manifest.sha256 ./models/
RUN python models_fetch.py models/manifest.sha256 /models

# Lleva los pesos para probar los adaptadores con el modelo real: tampoco se publica, ni en un
# registro ni en una caché compartida. `strace` solo aquí: ve las escrituras del código nativo.
FROM deps AS test
RUN apt-get update && apt-get install -y --no-install-recommends make strace && rm -rf /var/lib/apt/lists/* \
 && pip install -r requirements-dev.txt
COPY . .
COPY --from=models /models ./models
CMD ["make", "ci"]

FROM deps AS runtime
# No se publica en ningún registro: se carga a mano y el `prune` de deploy.sh la respeta por esta etiqueta.
LABEL ec.tesis.carga=manual
COPY --from=models /models ./models
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini .
# El comparador falso solo existe en runtime-ci: si app/fakes llega aquí, la imagen no se construye.
RUN test ! -e app/fakes
RUN useradd -r -u 10001 svc
USER 10001
# Carga y ejecuta los tres motores sin red y con el usuario del servicio: un recorte de más o un
# paquete que falte rompen la construcción.
RUN --network=none --mount=type=tmpfs,target=/tmp python -m app.loader
# Cargar los modelos tarda: se consulta cada 5 s durante el arranque.
HEALTHCHECK --start-period=90s --start-interval=5s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"
CMD ["uvicorn", "--factory", "app.main:build_app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--no-access-log", "--log-level", "warning"]

# SOLO para las pruebas de aceptación del CI (docker-compose.ci.yml). Añade un comparador de prueba
# que acepta los fotogramas sintéticos de Playwright. Nunca se publica: cd.yml no construye bio-svc.
# El código de producción no contiene ningún "modo prueba": el comparador falso solo existe aquí.
FROM runtime AS runtime-ci
# Sobrescribe la etiqueta heredada: deploy.sh y rollback.sh solo aceptan "manual".
LABEL ec.tesis.carga=ci
COPY tests/fakes ./app/fakes
# Arranca su propia factoría, que inyecta el comparador en app.main.build_app.
CMD ["uvicorn", "--factory", "app.fakes.comparador_prueba:build_app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--no-access-log", "--log-level", "warning"]
