---
paths:
  - "services/auth-svc/**"
---

# Aprendizajes del rol auth-python

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`

- 2026-12-12 · #98 · En la imagen `test`, `make ci` falla en `lint` si el código se monta en solo lectura (ruff no puede escribir su caché): reconstruir la imagen en vez de montar.
- 2026-12-15 · #233 · El host trae Python 3.10 sin `venv`: las pruebas se corren con `docker build --target test` y el código montado (`--user $(id -u)`, `-e RUFF_CACHE_DIR=/tmp/ruff`); el integration necesita `DB_PASSWORD_FILE` (el Makefile lo crea desde `DB_PASSWORD`; con `pytest` suelto hay que crearlo).
- 2026-12-15 · #233 · El hook de la shell bloquea heredocs que mencionan variables de entorno o secretos: crea y edita archivos con Write/Edit, no con `cat <<EOF` ni `python - <<EOF`.
- 2026-12-15 · #233 · `rowcount` de un `INSERT … ON CONFLICT` hecho con una entidad ORM no es fiable: usa `.returning(...)` y comprueba si devolvió fila.
- 2026-12-15 · #233 · Dobles de `FakeRepository`: `find_account_by_id` y `find_account` deben aplicar los mismos contadores (`failures`, `locks`), o las pruebas de bloqueo pasan en falso.

- 2026-12-20 · #204 · Sin Docker: `pip install --user uv`, `uv venv --python 3.12` y `pgserver` dan Postgres embebido para `make test-integration`; le falta `citext` (falla ADM-004 y AUT-001 por mayúsculas), así que el CI en imagen sigue siendo la referencia.
- 2026-12-21 · #103 · `infra/tests` (PLT-006) exige en el compose toda variable leída con `_secret(env, "X")` o `_signing_key(env, "X")`; un secreto ya montado sin variable se lee con ruta por defecto en `/run/secrets/`.
- 2026-12-21 · #103 · Para migrar en `pgserver`, un sustituto de `citext` en el venv desechable (`citext.control` y `CREATE DOMAIN citext AS text`) basta; solo fallan ADM-004 y AUT-001.
- 2026-12-21 · #70 · `File`/`Form`/`UploadFile` de Starlette vuelcan a disco a partir de 1 MB: las capturas faciales se leen de `request.stream()` y se analizan en memoria (`app/face_routes.py`).
- 2026-12-21 · #70 · En las pruebas unitarias, dos llamadas a `add_account` con el mismo correo se pisan en `FakeRepository`: da un `email` distinto al segundo usuario.
