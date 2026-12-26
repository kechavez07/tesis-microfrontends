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
- 2026-12-25 · #72 · Solo `bio-svc` `runtime-ci` (override ci) permite llegar a `ACTIVA`: su comparador iguala píxeles (misma imagen = mismo rostro); con otra etapa `/bff/auth/face/enroll` da 502. Exige `BIO_UMBRAL_TAU=0.5`.
- 2026-12-25 · #72 · La captura de `mf-sso` no depende de que MediaPipe detecte un rostro: un `getUserMedia` sustituido por un lienzo liso basta para recorrer las pantallas (`support/ui.ts`).
- 2026-12-25 · #72 · Las cuentas semilla se comparten y el primer ingreso las cambia: usa `workers: 1`, y para cambiar una cuenta crea una `zz.*` por la API de administración (`newUser`); lo que desactive una semilla va en el último proyecto.
- 2026-12-25 · #72 · Que se monte el título de un módulo no prueba que sus datos carguen (FE-013 y FE-023 pasaban con Biblioteca en 502): comprueba también un elemento que venga de su `/graphql/<módulo>`.
- 2026-12-25 · #72 · Cada acción que regenera la sesión (enrolar) cambia el CSRF: pide `GET /bff/session` otra vez o el 403 del CSRF tapa la respuesta que quieres probar.
- 2026-12-25 · #72 · `docker-compose.yml` fija `name: plataforma`: los comandos literales del job `aceptacion` recrean un stack local de ese nombre; reprodúcelo desde una copia limpia con `-p` y override.
