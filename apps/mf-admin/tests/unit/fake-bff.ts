// In-memory double of the bff for contracts/graphql/{admin,academico}.graphql.
import { vi } from 'vitest';

type Role = 'ESTUDIANTE' | 'DOCENTE' | 'ADMIN';
type State = 'ACTIVO' | 'SUSPENDIDO' | 'BLOQUEADO';
type Semester = 'PRIMERO' | 'SEGUNDO';
/** Every variable any of the operations takes. */
type Variables = {
  limite: number;
  desplazamiento: number;
  usuarioIds: string[];
  usuarioId: string;
  rol: Role;
  entrada: { usuarioId: string; email: string; rol: Role; semestre: Semester };
};

export const user = (id: string, email: string, rol: Role, estado: State = 'ACTIVO') => ({
  id,
  email,
  nombreCompleto: `Nombre ${id}`,
  rol,
  estado,
});

type Options = {
  users?: ReturnType<typeof user>[];
  semesters?: Record<string, Semester>;
  /** Error codes to answer, one per call, before the operation starts succeeding. */
  failures?: Record<string, string[]>;
};

export function fakeBff({ users = [], semesters = {}, failures = {} }: Options) {
  const calls: { url: string; operationName: string; variables: Variables }[] = [];

  const operations: Record<string, (v: Variables) => object> = {
    Usuarios: ({ limite, desplazamiento }) => ({
      usuarios: {
        elementos: users.slice(desplazamiento, desplazamiento + limite).map((u) => ({ ...u })),
        total: users.length,
      },
    }),
    Asignaciones: ({ usuarioIds }) => ({
      asignaciones: (usuarioIds as string[])
        .filter((id) => semesters[id])
        .map((id) => ({ usuarioId: id, semestre: semesters[id] })),
    }),
    CrearUsuario: ({ entrada }) => {
      const created = { ...user('new-1', entrada.email, entrada.rol), ...entrada };
      users.push(created);
      return { crearUsuario: { usuario: created, passwordTemporal: 'Temp-Password-123' } };
    },
    AsignarSemestre: ({ entrada }) => {
      semesters[entrada.usuarioId] = entrada.semestre;
      return { asignarSemestre: { usuarioId: entrada.usuarioId } };
    },
    RetirarAsignacion: ({ usuarioId }) => {
      delete semesters[usuarioId];
      return { retirarAsignacion: true };
    },
    CambiarRol: ({ usuarioId, rol }) => {
      const found = users.find((u) => u.id === usuarioId)!;
      found.rol = rol;
      return { cambiarRol: { ...found } };
    },
    DesactivarUsuario: ({ usuarioId }) => {
      const found = users.find((u) => u.id === usuarioId)!;
      found.estado = 'SUSPENDIDO';
      return { desactivarUsuario: { ...found } };
    },
  };

  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url === '/bff/session') return Response.json({ csrfToken: 'csrf-1' });
      const { operationName, variables } = JSON.parse(String(init?.body));
      calls.push({ url, operationName, variables });
      // Suspension happens in auth-svc even when the later revocation fails (ADM-007).
      const code = failures[operationName]?.shift();
      if (code) {
        if (operationName === 'DesactivarUsuario') operations[operationName](variables);
        return Response.json({
          data: null,
          errors: [{ message: 'server detail', extensions: { code } }],
        });
      }
      return Response.json({ data: operations[operationName](variables) });
    }),
  );

  const of = (name: string) => calls.filter((call) => call.operationName === name);
  return {
    variablesOf: (name: string) => of(name).map((call) => call.variables),
    urlsOf: (name: string) => of(name).map((call) => call.url),
  };
}
