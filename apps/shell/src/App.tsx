import type { Sesion } from '@tesis/shell-contract';
import { useEffect, useState, useSyncExternalStore, type MouseEvent } from 'react';
import type { ModuleLoader } from './loader';
import MyAccount from './MyAccount';
import ModuleOutlet from './ModuleOutlet';
import { ACCOUNT_ROUTE, ADMIN_ROUTE, MODULES } from './registry';
import type { SessionStore, StartResult } from './session';

export interface AppProps {
  store: SessionStore;
  loader: ModuleLoader;
}

function subscribeToUrl(onChange: () => void) {
  window.addEventListener('popstate', onChange);
  return () => window.removeEventListener('popstate', onChange);
}

const allowed = (roles: Sesion['roles'], required: Sesion['roles'] | readonly string[]) =>
  roles.some((role) => required.includes(role));

/** Plain clicks stay in the document; new-tab and similar clicks keep the browser behaviour. */
function navigateInShell(event: MouseEvent<HTMLAnchorElement>, path: string) {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  if (window.location.pathname !== path) window.history.pushState({}, '', path);
}

export default function App({ store, loader }: AppProps) {
  const path = useSyncExternalStore(subscribeToUrl, () => window.location.pathname);
  const session = useSyncExternalStore(store.onSessionEvent, store.getSession);
  const [start, setStart] = useState<StartResult | 'loading'>('loading');
  const [logoutFailed, setLogoutFailed] = useState(false);

  const [revoked, setRevoked] = useState(false);

  useEffect(() => {
    void store.start().then(setStart);
  }, [store]);

  if (start === 'failed') {
    return (
      <main>
        <p role="alert">No se pudo cargar la sesión.</p>
        <button
          type="button"
          onClick={() => {
            setStart('loading');
            void store.start().then(setStart);
          }}
        >
          Reintentar
        </button>
      </main>
    );
  }

  // The revocation closed every session: only the notice and the way to sign in again remain.
  if (revoked) {
    return (
      <main>
        <h1>Consentimiento revocado</h1>
        <p role="status">
          Se cerraron todas sus sesiones. En su siguiente ingreso se le pedirá un nuevo registro
          facial.
        </p>
        <a href="/sso">Ir a iniciar sesión</a>
      </main>
    );
  }

  // Without an active session nothing of the user is shown (FE-016).
  if (!session) {
    return (
      <main>
        <p role="status">Cargando…</p>
      </main>
    );
  }

  const modules = Object.values(MODULES);
  const current = modules.find(({ prefijo }) => path === prefijo || path.startsWith(`${prefijo}/`));

  return (
    <>
      <header>
        <nav aria-label="Secciones">
          <ul>
            {modules
              .filter(({ roles }) => allowed(session.roles, roles))
              .map(({ nombre, prefijo, etiqueta }) => (
                <li key={nombre}>
                  <a href={prefijo} onClick={(event) => navigateInShell(event, prefijo)}>
                    {etiqueta}
                  </a>
                </li>
              ))}
            {allowed(session.roles, ADMIN_ROUTE.roles) && (
              <li>
                <a href={ADMIN_ROUTE.prefijo}>{ADMIN_ROUTE.etiqueta}</a>
              </li>
            )}
          </ul>
        </nav>
        <a
          href={ACCOUNT_ROUTE.prefijo}
          onClick={(event) => navigateInShell(event, ACCOUNT_ROUTE.prefijo)}
        >
          {ACCOUNT_ROUTE.etiqueta}
        </a>
        <button
          type="button"
          onClick={() => {
            setLogoutFailed(false);
            void store.logout().catch(() => setLogoutFailed(true));
          }}
        >
          Cerrar sesión
        </button>
        {logoutFailed && <p role="alert">No se pudo cerrar la sesión. Inténtelo de nuevo.</p>}
      </header>
      <main>
        {path === ACCOUNT_ROUTE.prefijo && (
          <MyAccount onRevoke={() => store.revokeConsent().then(() => setRevoked(true))} />
        )}
        {!current && path !== ACCOUNT_ROUTE.prefijo && <h1>Plataforma universitaria</h1>}
        {current &&
          (allowed(session.roles, current.roles) ? (
            <ModuleOutlet key={current.nombre} module={current} loader={loader} />
          ) : (
            <p>Sin acceso</p>
          ))}
      </main>
    </>
  );
}
