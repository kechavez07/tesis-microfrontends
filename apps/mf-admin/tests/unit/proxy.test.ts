// @vitest-environment node
import { NextRequest } from 'next/server';
import { describe, expect, it } from 'vitest';
import { proxy } from '../../proxy';

const policyOf = () =>
  proxy(new NextRequest('https://localhost/admin')).headers.get('Content-Security-Policy') ?? '';

describe('mf-admin CSP', () => {
  it('allows scripts only through a per-request nonce', () => {
    const policy = policyOf();
    const nonce = /script-src 'self' 'nonce-([^']+)' 'strict-dynamic'/.exec(policy)?.[1];

    expect(nonce).toBeDefined();
    expect(policy).not.toMatch(/unsafe-inline|unsafe-eval/);
    expect(policy).toContain("frame-ancestors 'none'");
    expect(policyOf()).not.toContain(nonce);
  });
});
