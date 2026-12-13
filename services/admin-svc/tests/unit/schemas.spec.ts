import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

// The image is built from services/admin-svc alone, so it ships a copy of the contracts.
// This is what keeps the copy honest. In CI the repository contracts are mounted at /contracts.
const CONTRACTS = resolve(__dirname, '../../../../contracts/graphql');
const PACKAGED = resolve(__dirname, '../../schemas');

describe('packaged GraphQL contracts', () => {
  it.each(['admin.graphql', 'errores.json'])('R6 %s is identical to its contract', (name) => {
    const read = (dir: string) => readFileSync(resolve(dir, name), 'utf8');

    expect(read(PACKAGED)).toBe(read(CONTRACTS));
  });
});
