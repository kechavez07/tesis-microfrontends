import type { Sesion } from '@tesis/shell-contract';

/** Skeleton view (#58): only what getSession() exposes. Courses and grades arrive with #100. */
export default function App({ session }: { session: Sesion | null }) {
  return (
    <main>
      <h1>Académico</h1>
      {session && (
        <dl>
          <dt>Nombre</dt>
          <dd>{session.nombre}</dd>
          <dt>Rol</dt>
          <dd>{session.roles.join(', ')}</dd>
        </dl>
      )}
    </main>
  );
}
