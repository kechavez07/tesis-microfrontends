# Contrato: API del shell para los microfrontends (D3, D4)

Todos los MFE dependen de esta interfaz y de nada más del shell. El shell la expone en `window.__shell` y, para Module Federation, como módulo `shell/api`.

```ts
interface ShellApi {
  /** fetch con credentials:'include' y X-CSRF-Token añadido. Lanza SessionEndedError ante 401. */
  authFetch(input: RequestInfo, init?: RequestInit): Promise<Response>;
  /** Token anti-CSRF de la sesión activa. Vive solo en memoria. Nunca es un JWT. */
  getCsrfToken(): string | null;
  /** Perfil y roles de la sesión activa (de GET /bff/session). */
  getSession(): { usuarioId: string; nombre: string; roles: Rol[] } | null;
  /** Suscripción a eventos de sesión. Devuelve una función para cancelar. */
  onSessionEvent(handler: (e: SessionEvent) => void): () => void;
  /** Cierra la sesión: POST /bff/auth/logout y publica session:ended. */
  logout(): Promise<void>;
}

type Rol = 'ESTUDIANTE' | 'DOCENTE' | 'ADMIN' | 'BIBLIOTECARIO';

type SessionEvent =
  | { type: 'session:started'; roles: Rol[] }
  | { type: 'session:ended'; reason: 'logout' | 'expired' | 'revoked' };
```

## Reglas

- Canal `BroadcastChannel('auth')`. Solo transporta eventos, nunca credenciales.
- Al recibir `session:ended`, cada MFE limpia su estado en memoria y cachés de Apollo; el shell redirige a `/sso`.
- Toda llamada de datos usa `POST /graphql/<módulo>` (`admin`, `academico` o `biblioteca`) con `Content-Type: application/json`. Cada MFE usa solo el endpoint de su módulo; no hay consultas entre módulos (ADR-0011). Un módulo desconocido devuelve 404.
- 401 del `bff` significa "sesión terminada" (el `bff` nunca devuelve 200 con `UNAUTHENTICATED`). 403 significa "CSRF u Origin inválido", "rol insuficiente" o "sesión pendiente de enrolamiento"; nunca es fin de sesión: `authFetch` no lanza `SessionEndedError` ni se publica `session:ended`.

## Sesión pendiente de enrolamiento (FE-008)

`GET /bff/session` puede responder `estado: "PENDIENTE_ENROLAMIENTO"` (`contracts/openapi/bff-auth.yaml` 0.2.0, ADR-0016): el usuario superó contraseña y TOTP, pero aún debe aceptar las condiciones y registrar el rostro.

- En ese estado el shell no monta ningún MFE de dominio (`mf-admin`, `mf-academico`, `mf-biblioteca`), no descarga su `remoteEntry` ni sus bundles, no llama a `/graphql/*` y lleva al usuario a `/sso`, venga de la ruta que venga.
- `getSession()` devuelve `null` mientras la sesión no esté en `ACTIVA`, y no se publica `session:started` hasta entonces.
- `mf-sso` completa el flujo con `GET /bff/auth/condiciones`, `POST /bff/auth/condiciones/aceptacion` y `POST /bff/auth/face/enroll*`. Tras un enrolamiento correcto (201, cookie y `csrfToken` regenerados), el shell vuelve a leer `GET /bff/session`, guarda el `csrfToken` nuevo y, ya en `ACTIVA`, publica `session:started`.
- Cualquier otra petición en ese estado responde 403. El estado caduca a los 15 min; el 401 siguiente sí es fin de sesión (`session:ended`, `reason: 'expired'`).
- «Mi cuenta» (solo en `ACTIVA`) revoca el consentimiento con `POST /bff/auth/consentimiento/revocacion`; tras el 204 el shell publica `session:ended` con `reason: 'revoked'`.

## Adaptadores por stack

| Stack | Cómo se cumple el contrato |
|---|---|
| React (`shell`, `mf-sso`, `mf-academico`) | `packages/graphql-client` recibe el módulo como parámetro y construye ``HttpLink({ uri: `/graphql/${modulo}`, credentials: 'include' })`` + `setContext` que añade `X-CSRF-Token` + `onError` que ante 401 llama a `logout`/emite `session:ended`. |
| Next.js (`mf-admin`) | Cliente igual que React. En SSR, el servidor reenvía la cookie entrante al `bff` por `net-app`; nunca la guarda ni la registra. |
| Angular (`mf-biblioteca`) | `HttpInterceptor` funcional con `withCredentials: true` y cabecera `X-CSRF-Token`, usado por apollo-angular; ante 401 emite `session:ended`. |
