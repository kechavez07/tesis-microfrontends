---
paths:
  - "tests/**"
  - "docs/evidencias/**"
---

# Aprendizajes del rol qa-aceptacion

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`


- 2026-12-13 · #91 · Los escenarios de rechazo indistinguible (AUT-004, AUT-014) necesitan probar antes que la cuenta existe; sin semillas pasan en vacío.
- 2026-12-13 · #91 · Todo POST al BFF desde `request` debe enviar `Origin` (si no, 403); usa el fixture `origin`.
- 2026-12-13 · #91 · El `trace` de Playwright guarda los cuerpos de las peticiones: queda en `off`; no lo reactives en pruebas con contraseñas o códigos.
- 2026-12-21 · #107 · k6 entrega `setup_data` (con las cookies) a `handleSummary`: el resultado solo copia métricas, nunca `data` entero.
- 2026-12-21 · #72 · `generar_aceptacion.py` solo busca el ID en el archivo de la capacidad y `trazabilidad.py` cuenta cualquier `[ID]` como prueba activa, comentarios incluidos: un puntero a otro archivo solo vale si la prueba de allí está activa.
- 2026-12-21 · #72 · Para no tocar un stack ya levantado: override fuera del repo con otro `name`, puertos, subred de `net-edge`, `APP_ORIGIN` y etiquetas de imagen; en WSL el 8080 puede no exponerse.
- 2026-12-21 · #90 · Fija `ip_range` de `net-edge` fuera de `172.x` en el override (p. ej. `10.99.250.0/24`): Docker puede dar `172.31.0.0/16` a otra red del mismo proyecto. Una base nueva = otro `-p` de Compose.
- 2026-12-21 · #91 · Sin comparador de prueba no hay sesión `ACTIVA`: `/bff/auth/face/enroll` da 502; el reto de enrolamiento sí responde 201.
