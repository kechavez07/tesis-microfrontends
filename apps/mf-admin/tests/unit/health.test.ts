// @vitest-environment node
import { describe, expect, it } from 'vitest';
import { GET } from '../../app/api/health/route';

describe('GET /api/health (scaffold de mf-admin)', () => {
  it('responde 200 con estado ok', async () => {
    const res = await GET();
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ status: 'ok' });
  });
});
