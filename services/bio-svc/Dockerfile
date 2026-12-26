# syntax=docker/dockerfile:1.7
FROM python:3.12.16-slim AS deps
WORKDIR /app
# El tope de píxeles impide que un JPEG diminuto se expanda al decodificarlo: 2 MP son 6 MB por
# fotograma y unos 90 MB por petición de 15. Una captura 1920x1080 (2,07 MP) lo supera.
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1 OPENCV_IO_MAX_IMAGE_PIXELS=2000000
# `mediapipe` importa matplotlib, que necesita una carpeta de caché: la raíz es de solo lectura.
ENV MPLCONFIGDIR=/tmp/matplotlib
# Bibliotecas que carga la parte nativa de MediaPipe.
RUN apt-get update && apt-get install -y --no-install-recommends libegl1 libgles2 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements-dev.txt requirements-nodeps.txt ./
RUN pip install -r requirements.txt && pip install --no-deps -r requirements-nodeps.txt

# Pesos verificados contra models/manifest.sha256: un hash distinto rompe la construcción (R15).
# La imagen lleva los pesos, así que no se publica en ningún registro (licencias-modelos.md).
FROM deps AS models
COPY app/models_fetch.py ./
COPY models/manifest.sha256 ./models/
RUN python models_fetch.py models/manifest.sha256 /models

# Lleva los pesos para probar los adaptadores con el modelo real: tampoco se publica, ni en un
# registro ni en una caché compartida.
FROM deps AS test
RUN apt-get update && apt-get install -y --no-install-recommends make && rm -rf /var/lib/apt/lists/* \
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
HEALTHCHECK CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"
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
