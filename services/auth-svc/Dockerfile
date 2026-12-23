# syntax=docker/dockerfile:1.7
FROM python:3.12.16-slim AS deps
WORKDIR /app
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements.txt

FROM deps AS test
RUN apt-get update && apt-get install -y --no-install-recommends make && rm -rf /var/lib/apt/lists/* \
 && pip install -r requirements-dev.txt
COPY . .
CMD ["make", "ci"]

FROM deps AS runtime
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini .
RUN useradd -r -u 10001 svc
USER 10001
HEALTHCHECK CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"
CMD ["uvicorn", "--factory", "app.main:build_app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--no-access-log", "--log-level", "warning"]
