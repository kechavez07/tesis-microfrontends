import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

// The image is built from services/bff alone, so it ships a copy of the SDLs (ADR-0011).
// This is what keeps the copy honest. In CI the repository contracts are mounted at /contracts.
const CONTRACTS = resolve(__dirname, '../../../../contracts/graphql');
const PACKAGED = resolve(__dirname, '../../schemas');

describe('packaged GraphQL schemas', () => {
  it.each(['admin', 'academico', 'biblioteca'])(
    'R6 %s.graphql is identical to its contract',
    (module) => {
      const read = (dir: string) => readFileSync(resolve(dir, `${module}.graphql`), 'utf8');

      expect(read(PACKAGED)).toBe(read(CONTRACTS));
    },
  );
});
