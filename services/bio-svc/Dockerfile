# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS deps
WORKDIR /app
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements.txt

FROM deps AS test
RUN apt-get update && apt-get install -y --no-install-recommends make && rm -rf /var/lib/apt/lists/* \
 && pip install -r requirements-dev.txt
COPY . .
CMD ["make", "ci"]

# Pesos de ArcFace y Silent-Face: versión fijada y verificada contra models/manifest.sha256.
# Etapa separada para que un cambio de código no vuelva a descargar los modelos.
FROM deps AS models
COPY app/models_fetch.py ./app/models_fetch.py
COPY models/manifest.sha256 ./models/
RUN python app/models_fetch.py --verify models/manifest.sha256 --dest /models

FROM deps AS runtime
COPY --from=models /models ./models
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini .
RUN useradd -r -u 10001 svc
USER 10001
HEALTHCHECK CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]

# SOLO para las pruebas de aceptación del CI (docker-compose.ci.yml). Añade un comparador de prueba
# que acepta los fotogramas sintéticos de Playwright. Nunca se publica: cd.yml construye "runtime".
# El código de producción no contiene ningún "modo prueba": el comparador falso solo existe aquí.
FROM runtime AS runtime-ci
COPY tests/fakes ./app/fakes
ENV BIO_COMPARADOR=app.fakes.comparador_prueba
