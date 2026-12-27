// Operations of contracts/graphql/admin.graphql, plus the semester ones of academico.graphql that
// ADR-0020 assigns to mf-admin.
import type { Rol } from './roles';
import { graphql } from './graphql';

export type Semester = 'PRIMERO' | 'SEGUNDO';

export type User = {
  id: string;
  email: string;
  nombreCompleto: string;
  rol: Rol;
  estado: 'ACTIVO' | 'SUSPENDIDO' | 'BLOQUEADO';
};

export type NewUser = Pick<User, 'email' | 'nombreCompleto' | 'rol'>;

const USER_FIELDS = 'id email nombreCompleto rol estado';

export const PAGE_SIZE = 20;

export async function listUsers(offset: number) {
  const data = await graphql<{ usuarios: { elementos: User[]; total: number } }>(
    'admin',
    'Usuarios',
    `query Usuarios($limite: Int, $desplazamiento: Int) {
      usuarios(limite: $limite, desplazamiento: $desplazamiento) {
        elementos { ${USER_FIELDS} }
        total
      }
    }`,
    { limite: PAGE_SIZE, desplazamiento: offset },
  );
  return data.usuarios;
}

/** Semester by user id. Administrators have none, and the query rejects an empty list. */
export async function listSemesters(users: User[]): Promise<Record<string, Semester>> {
  const ids = users.filter((user) => user.rol !== 'ADMIN').map((user) => user.id);
  if (ids.length === 0) return {};
  const data = await graphql<{ asignaciones: { usuarioId: string; semestre: Semester }[] }>(
    'academico',
    'Asignaciones',
    `
      query Asignaciones($usuarioIds: [ID!]!) {
        asignaciones(usuarioIds: $usuarioIds) {
          usuarioId
          semestre
        }
      }
    `,
    { usuarioIds: ids },
  );
  return Object.fromEntries(data.asignaciones.map((item) => [item.usuarioId, item.semestre]));
}

export async function createUser(entrada: NewUser) {
  const data = await graphql<{ crearUsuario: { usuario: User; passwordTemporal: string } }>(
    'admin',
    'CrearUsuario',
    `mutation CrearUsuario($entrada: EntradaUsuario!) {
      crearUsuario(entrada: $entrada) { usuario { ${USER_FIELDS} } passwordTemporal }
    }`,
    { entrada },
  );
  return data.crearUsuario;
}

export async function changeRole(usuarioId: string, rol: Rol) {
  await graphql(
    'admin',
    'CambiarRol',
    `
      mutation CambiarRol($usuarioId: ID!, $rol: Rol!) {
        cambiarRol(usuarioId: $usuarioId, rol: $rol) {
          id
        }
      }
    `,
    { usuarioId, rol },
  );
}

export async function deactivateUser(usuarioId: string) {
  await graphql(
    'admin',
    'DesactivarUsuario',
    `
      mutation DesactivarUsuario($usuarioId: ID!) {
        desactivarUsuario(usuarioId: $usuarioId) {
          id
        }
      }
    `,
    { usuarioId },
  );
}

/** Assigns the semester, or withdraws it when the role no longer has one. Both are idempotent. */
export async function setSemester(user: Omit<User, 'email' | 'estado'>, semestre: Semester | null) {
  if (user.rol === 'ADMIN' || !semestre) {
    await graphql(
      'academico',
      'RetirarAsignacion',
      `
        mutation RetirarAsignacion($usuarioId: ID!) {
          retirarAsignacion(usuarioId: $usuarioId)
        }
      `,
      { usuarioId: user.id },
    );
    return;
  }
  await graphql(
    'academico',
    'AsignarSemestre',
    `
      mutation AsignarSemestre($entrada: EntradaAsignacion!) {
        asignarSemestre(entrada: $entrada) {
          usuarioId
        }
      }
    `,
    {
      entrada: { usuarioId: user.id, perfil: user.rol, semestre, nombre: user.nombreCompleto },
    },
  );
}
