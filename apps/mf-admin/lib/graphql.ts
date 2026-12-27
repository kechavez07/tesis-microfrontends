// POST /graphql/<module> through the session adapter. Server messages are never shown: the
// `extensions.code` picks the text of contracts/graphql/errores.json (R14).
import { authFetch, SessionEndedError } from './session';

const MESSAGES: Record<string, string> = {
  BAD_USER_INPUT: 'Solicitud no válida',
  FORBIDDEN: 'Operación no permitida',
  NOT_FOUND: 'Recurso no encontrado',
  EMAIL_EN_USO: 'El correo ya está registrado',
};
const GENERIC = 'Error interno';

export function messageOf(error: unknown) {
  return error instanceof GraphqlError ? (MESSAGES[error.code] ?? GENERIC) : GENERIC;
}

export const isSessionEnd = (error: unknown) => error instanceof SessionEndedError;

class GraphqlError extends Error {
  constructor(readonly code: string) {
    super(code);
  }
}

export async function graphql<T>(
  module: 'admin' | 'academico',
  operationName: string,
  query: string,
  variables: Record<string, unknown>,
) {
  const response = await authFetch(`/graphql/${module}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ operationName, query, variables }),
  });
  if (!response.ok) throw new GraphqlError(response.status === 403 ? 'FORBIDDEN' : 'HTTP');
  const body = (await response.json()) as {
    data?: T | null;
    errors?: { extensions?: { code?: string } }[];
  };
  if (body.errors?.length || !body.data) {
    throw new GraphqlError(body.errors?.[0]?.extensions?.code ?? 'INTERNAL_SERVER_ERROR');
  }
  return body.data;
}
