import { Kind, parse, visit } from 'graphql';
import type { Operation } from './domain.client';
import { MAX_TOKENS } from './operation.validator';

/** The longest legitimate value in the contracts is an email of 254 characters. */
const MAX_STRING = 1000;
/** Bounds what comments, aliases and names can carry, none of which is a string value. */
const MAX_QUERY = 10_000;

/** Characters are code points, so one outside the basic plane counts once. */
const longerThan = (value: string, max: number): boolean =>
  value.length > max && [...value].length > max;

/** Walks values and object keys with a stack: the nesting depth comes from the client. */
function hasLongString(root: unknown): boolean {
  const pending: unknown[] = [root];
  while (pending.length > 0) {
    const value = pending.pop();
    if (typeof value === 'string') {
      if (longerThan(value, MAX_STRING)) {
        return true;
      }
    } else if (typeof value === 'object' && value !== null) {
      for (const [key, child] of Object.entries(value)) {
        pending.push(key, child);
      }
    }
  }
  return false;
}

function hasLongLiteral(query: string): boolean {
  let found = false;
  try {
    visit(parse(query, { maxTokens: MAX_TOKENS }), {
      [Kind.STRING]: (node) => {
        found ||= longerThan(node.value, MAX_STRING);
      },
    });
  } catch {
    // A query that does not parse is rejected by the validator and never forwarded.
  }
  return found;
}

/**
 * Rejects long strings so an image cannot travel as one value (BIO-008, R6, R8). The limit is per
 * string: a blob split into many short values is bounded only by the body parser.
 */
export function exceedsSizeLimits({ query, variables, operationName }: Operation): boolean {
  // The query is measured before it is parsed.
  return (
    longerThan(query, MAX_QUERY) ||
    longerThan(operationName ?? '', MAX_STRING) ||
    hasLongString(variables) ||
    hasLongLiteral(query)
  );
}
