import { readFileSync } from 'node:fs';
import { join } from 'node:path';

/** Packaged copies of contracts/graphql/, kept identical by tests/unit/schemas.spec.ts. */
const SCHEMAS = join(__dirname, '..', '..', 'schemas');

export type ErrorCode =
  'BAD_USER_INPUT' | 'FORBIDDEN' | 'INTERNAL_SERVER_ERROR' | 'NOT_FOUND' | 'EMAIL_EN_USO';

export const typeDefs = readFileSync(join(SCHEMAS, 'admin.graphql'), 'utf8');

export const messages = (
  JSON.parse(readFileSync(join(SCHEMAS, 'errores.json'), 'utf8')) as {
    mensajes: Record<ErrorCode, string>;
  }
).mensajes;

/** An expected failure, answered with its own catalogue code (ADR-0023). */
export class DomainError extends Error {
  constructor(readonly code: ErrorCode) {
    super(code);
  }
}
