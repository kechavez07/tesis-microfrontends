import { CANAL_AUTH } from '@tesis/shell-contract';
import { describe, expect, it } from 'vitest';

describe('shell contract package', () => {
  it('resolves the published types package as a real dependency', () => {
    expect(CANAL_AUTH).toBe('auth');
  });
});
