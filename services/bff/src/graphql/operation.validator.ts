import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import {
  buildSchema,
  type DocumentNode,
  getOperationAST,
  Kind,
  parse,
  type SelectionSetNode,
  validate,
  visit,
} from 'graphql';

export const MODULES = ['admin', 'academico', 'biblioteca'] as const;
export type ModuleName = (typeof MODULES)[number];

export const MAX_TOKENS = 2000;
const MAX_DEPTH = 8;
const MAX_FIELDS = 100;

interface Cost {
  depth: number;
  fields: number;
}

/** Cost after expanding fragments. Each fragment is measured once; cycles are already rejected. */
function withinLimits(document: DocumentNode): boolean {
  const fragments = new Map<string, SelectionSetNode>();
  for (const definition of document.definitions) {
    if (definition.kind === Kind.FRAGMENT_DEFINITION) {
      fragments.set(definition.name.value, definition.selectionSet);
    }
  }
  const measured = new Map<string, Cost>();
  const measure = (set: SelectionSetNode): Cost => {
    let depth = 0;
    let fields = 0;
    for (const selection of set.selections) {
      let cost: Cost;
      if (selection.kind === Kind.FIELD) {
        const child = selection.selectionSet
          ? measure(selection.selectionSet)
          : { depth: 0, fields: 0 };
        cost = { depth: child.depth + 1, fields: child.fields + 1 };
      } else if (selection.kind === Kind.INLINE_FRAGMENT) {
        cost = measure(selection.selectionSet);
      } else {
        const name = selection.name.value;
        cost = measured.get(name) ?? measure(fragments.get(name) as SelectionSetNode);
        measured.set(name, cost);
      }
      depth = Math.max(depth, cost.depth);
      fields += cost.fields;
    }
    return { depth, fields };
  };
  let total = 0;
  for (const definition of document.definitions) {
    if (definition.kind === Kind.OPERATION_DEFINITION) {
      const { depth, fields } = measure(definition.selectionSet);
      total += fields;
      if (depth > MAX_DEPTH) {
        return false;
      }
    }
  }
  return total <= MAX_FIELDS;
}

function usesIntrospection(document: DocumentNode): boolean {
  let found = false;
  visit(document, {
    Field(node) {
      found ||= node.name.value === '__schema' || node.name.value === '__type';
    },
  });
  return found;
}

/**
 * Checks an operation against the SDL of its module (R6). It answers only yes or no, so no
 * schema detail or suggestion can reach the client (R14).
 */
export function createOperationValidator(introspection: boolean) {
  // src/graphql and dist/graphql are both two levels below the folder that holds `schemas`.
  const load = (module: ModuleName) =>
    buildSchema(readFileSync(resolve(__dirname, `../../schemas/${module}.graphql`), 'utf8'));
  const schemas = {
    admin: load('admin'),
    academico: load('academico'),
    biblioteca: load('biblioteca'),
  };

  return (module: ModuleName, query: string, operationName?: string): boolean => {
    try {
      const document = parse(query, { maxTokens: MAX_TOKENS });
      // graphql 16 accepts an operation whose root type the schema lacks (a subscription).
      const supported = document.definitions.every(
        (definition) =>
          definition.kind !== Kind.OPERATION_DEFINITION ||
          Boolean(schemas[module].getRootType(definition.operation)),
      );
      return (
        supported &&
        validate(schemas[module], document).length === 0 &&
        Boolean(getOperationAST(document, operationName)) &&
        withinLimits(document) &&
        (introspection || !usesIntrospection(document))
      );
    } catch {
      return false;
    }
  };
}
