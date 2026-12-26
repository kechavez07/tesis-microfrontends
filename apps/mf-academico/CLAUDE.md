# mf-academico — gestión académica

**Stack:** React + Vite + TypeScript + React Router + Apollo Client.
**Subagente:** `frontend-react`. **Contratos:** `contracts/shell-api.md`, `contracts/manifiesto.md`, `contracts/graphql/academico.graphql`.

## Responsabilidad
Cursos, matrículas y calificaciones para `ESTUDIANTE` y `DOCENTE`.

## Composición (ADR-0015)
- El shell monta `<mf-academico>`; `src/main.tsx` solo lo registra (una vez).
- `shadowRoot` abierto y estilos con `adoptedStyleSheets` (`src/styles.ts`). Nada en `document.head` ni en `document.body`; los portales y diálogos van dentro del `shadowRoot`.
- `window.__shell` solo se lee, al conectarse. Sin él no se muestran datos ni se hacen peticiones.
- `getSession()` se relee en cada evento de `onSessionEvent`; no guardes copias de la sesión.
- `BrowserRouter basename="/academico"`. El `historyBridge` es del shell: el módulo nunca envuelve `history`.
- Los tipos vienen de `@tesis/shell-contract` (`file:`); no los copies.

## Reglas locales
- Todas las operaciones por `/graphql/academico` con el cliente del shell. Nunca llamadas directas a `academico-svc`.
- La UI oculta acciones por rol, pero la autorización real es de `academico-svc`.
- Con `session:ended` se descarta el cliente y se crea otro (`clearStore()` es asíncrono).
- El cliente sale de `@tesis/graphql-client` (`packages/`, con `preserveSymlinks`).
- `tests/fixtures/academico.graphql` es copia del contrato (la imagen de pruebas no incluye `contracts/`).
- Prohibido insertar HTML sin sanear (`dangerouslySetInnerHTML`, `innerHTML`…): lo rechaza el lint.

## Compilación y publicación
Activos en `/mf/academico/` (Vite en modo librería, `base: '/mf/academico/'`, un solo JS con hash, sin `import()` ni CSS aparte) y `manifest.json` según `contracts/manifiesto.md`. `/academico` y sus subrutas las sirve el shell. Healthcheck de nginx en `/healthz`.

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --build-context packages=packages --target test -t t apps/mf-academico && docker run --rm t make ci`.

Ciclo TDD rápido (local): `npm ci` y luego `npm test -- --run`. El módulo no muestra datos sin el shell.
