import type { ApolloServerPlugin } from '@apollo/server';
import { unwrapResolverError } from '@apollo/server/errors';
import { GraphQLError, type GraphQLFormattedError } from 'graphql';
import type { WriteLog } from '../logging';
import { DomainError, type ErrorCode, messages } from './catalog';
import type { GqlContext } from './context';

/** Codes Apollo gives to a request it cannot execute. */
const REQUEST_CODES = new Set([
  'GRAPHQL_PARSE_FAILED',
  'GRAPHQL_VALIDATION_FAILED',
  'BAD_USER_INPUT',
  'BAD_REQUEST',
  'OPERATION_RESOLUTION_FAILURE',
]);

/** Only `message`, `path` and `extensions.code` leave the service (ADM-010, R14). */
export function formatError(
  formatted: GraphQLFormattedError,
  error: unknown,
): GraphQLFormattedError {
  const original = unwrapResolverError(error);
  let code: ErrorCode = 'INTERNAL_SERVER_ERROR';
  if (original instanceof DomainError) {
    code = original.code;
  } else if (REQUEST_CODES.has(String(formatted.extensions?.code))) {
    code = 'BAD_USER_INPUT';
  }
  return {
    message: messages[code],
    ...(formatted.path && { path: formatted.path }),
    extensions: { code },
  };
}

/** Logs unexpected failures: class and stack frames, never the message, which may hold data (R11). */
export function errorLog(writeLog: WriteLog): ApolloServerPlugin<GqlContext> {
  return {
    requestDidStart: () =>
      Promise.resolve({
        didEncounterErrors: ({ errors, contextValue }) => {
          for (const { originalError } of errors) {
            if (
              !originalError ||
              originalError instanceof DomainError ||
              originalError instanceof GraphQLError
            ) {
              continue;
            }
            writeLog(
              JSON.stringify({
                time: new Date().toISOString(),
                level: 'error',
                correlation_id: contextValue.res.locals.correlationId,
                message: 'graphql operation failed',
                error_class: originalError.constructor.name,
                stack: originalError.stack?.split('\n').filter((line) => /^\s+at /.test(line)),
              }),
            );
          }
          return Promise.resolve();
        },
        willSendResponse: ({ response }) => {
          // The bff treats any other status as a broken service (ADR-0011 §6).
          response.http.status = 200;
          return Promise.resolve();
        },
      }),
  };
}
