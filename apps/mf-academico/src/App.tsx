import type { ApolloClient } from '@apollo/client';
import { ApolloProvider } from '@apollo/client/react';
import type { Sesion } from '@tesis/shell-contract';
import StudentView from './StudentView';
import TeacherView from './TeacherView';

interface Props {
  session: Sesion | null;
  client: ApolloClient | undefined;
}

/** The view follows the role; authorization is decided by academico-svc (R4). */
export default function App({ session, client }: Props) {
  return (
    <main>
      <h1>Académico</h1>
      {session && client && (
        <ApolloProvider client={client}>
          <dl>
            <dt>Nombre</dt>
            <dd>{session.nombre}</dd>
            <dt>Rol</dt>
            <dd>{session.roles.join(', ')}</dd>
          </dl>
          {session.roles.includes('DOCENTE') && <TeacherView />}
          {session.roles.includes('ESTUDIANTE') && <StudentView />}
        </ApolloProvider>
      )}
    </main>
  );
}
