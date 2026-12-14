import { CombinedGraphQLErrors } from '@apollo/client';

// Own copy per `extensions.code` (contracts/graphql/errores.json); server messages are never shown (R14).
const MESSAGES: Partial<Record<string, string>> = {
  SIN_EJEMPLARES: 'No hay ejemplares disponibles',
  LIMITE_RESERVAS: 'Se alcanzó el límite de reservas',
};

export function errorMessage(error: unknown): string {
  const code = CombinedGraphQLErrors.is(error) ? error.errors[0]?.extensions?.['code'] : undefined;
  return (
    (typeof code === 'string' ? MESSAGES[code] : undefined) ?? 'No se pudo completar la operación'
  );
}
