import { CombinedGraphQLErrors } from '@apollo/client';
import type { Semester } from './operations';

export const SEMESTERS: Record<Semester, string> = {
  PRIMERO: 'Primer semestre',
  SEGUNDO: 'Segundo semestre',
};

// Own copy per `extensions.code` (contracts/graphql/errores.json); server messages are never shown (R14).
const ERRORS: Record<string, string> = {
  FORBIDDEN: 'No tienes permiso para esta operación.',
  BAD_USER_INPUT: 'La solicitud no es válida.',
};

export function errorMessage(error: unknown): string {
  const code = CombinedGraphQLErrors.is(error) ? error.errors[0]?.extensions?.['code'] : undefined;
  return ERRORS[String(code)] ?? 'No se pudo completar la operación. Inténtalo de nuevo.';
}
