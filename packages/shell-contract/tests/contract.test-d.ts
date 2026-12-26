// Type-level tests: `tsc --noEmit` is the runner. They pin the shapes published in
// contracts/shell-api.md and contracts/manifiesto.md.
import { CANAL_AUTH } from '../src/index';
import type { ManifiestoModulo, Rol, Sesion, SessionEvent, ShellApi } from '../src/index';
import '../src/global';

type Equal<A, B> =
  (<T>() => T extends A ? 1 : 2) extends <T>() => T extends B ? 1 : 2 ? true : false;
type Expect<T extends true> = T;

export type Assertions = [
  Expect<Equal<Rol, 'ESTUDIANTE' | 'DOCENTE' | 'ADMIN'>>,
  Expect<Equal<Sesion, { usuarioId: string; nombre: string; roles: Rol[] }>>,
  Expect<
    Equal<
      SessionEvent,
      | { type: 'session:started'; roles: Rol[] }
      | { type: 'session:ended'; reason: 'logout' | 'expired' | 'revoked' }
    >
  >,
  Expect<
    Equal<keyof ShellApi, 'authFetch' | 'getCsrfToken' | 'getSession' | 'onSessionEvent' | 'logout'>
  >,
  Expect<
    Equal<ShellApi['authFetch'], (input: RequestInfo, init?: RequestInit) => Promise<Response>>
  >,
  Expect<Equal<ShellApi['getCsrfToken'], () => string | null>>,
  Expect<Equal<ShellApi['getSession'], () => Sesion | null>>,
  Expect<Equal<ShellApi['onSessionEvent'], (handler: (e: SessionEvent) => void) => () => void>>,
  Expect<Equal<ShellApi['logout'], () => Promise<void>>>,
  Expect<
    Equal<ManifiestoModulo, { nombre: string; elemento: string; entry: string; integrity: string }>
  >,
  Expect<Equal<typeof CANAL_AUTH, 'auth'>>,
  // Fail closed: a module must handle the case where the shell is not there.
  Expect<Equal<Window['__shell'], Readonly<ShellApi> | undefined>>,
];

// @ts-expect-error BIBLIOTECARIO is out of scope (ADR-0022)
export const removedRole: Rol = 'BIBLIOTECARIO';

export function cannotReplaceShell(shell: ShellApi): void {
  // @ts-expect-error window.__shell is read-only
  window.__shell = shell;
}
