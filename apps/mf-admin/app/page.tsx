import { GoToSso } from '../components/GoToSso';
import { UsersPanel } from '../components/UsersPanel';
import { readAccess } from '../lib/access';

export default async function Page() {
  const access = await readAccess();
  return (
    <main>
      <h1>Administración</h1>
      {access === 'admin' && <UsersPanel />}
      {access === 'signed-out' && <GoToSso />}
      {access === 'forbidden' && (
        <>
          <h2>Sin acceso</h2>
          <p>Tu cuenta no puede usar Administración.</p>
          <p>
            {/* The shell is another app, outside this zone's basePath. */}
            {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
            <a href="/">Volver al inicio</a>
          </p>
        </>
      )}
      {access === 'unavailable' && (
        <p role="alert">
          El servicio no está disponible. <a href="/admin">Reintentar</a>
        </p>
      )}
    </main>
  );
}
