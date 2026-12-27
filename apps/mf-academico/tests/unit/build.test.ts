// @vitest-environment node
/// <reference types="node" />
import { mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { build, resolveConfig } from 'vite';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

// contracts/manifiesto.md, "Publicación": one hashed JS under /mf/academico/, no chunks.
describe('library build', () => {
  const outDir = mkdtempSync(join(tmpdir(), 'mf-academico-build-'));
  let files: string[] = [];

  beforeAll(async () => {
    // Vitest sets NODE_ENV=test, which would leak into the bundle.
    const previous = process.env.NODE_ENV;
    process.env.NODE_ENV = 'production';
    try {
      await build({ logLevel: 'silent', build: { outDir, emptyOutDir: true } });
    } finally {
      process.env.NODE_ENV = previous;
    }
    files = readdirSync(outDir, { recursive: true, encoding: 'utf8' });
  }, 60_000);

  afterAll(() => rmSync(outDir, { recursive: true, force: true }));

  it('[FE-009] publishes under /mf/academico/', async () => {
    const config = await resolveConfig({}, 'build');

    expect(config.base).toBe('/mf/academico/');
  });

  it('[FE-009] emits a single entry named mf-academico.<hash>.js and nothing else', () => {
    expect(files).toEqual([expect.stringMatching(/^mf-academico\.[A-Za-z0-9_-]{8,}\.js$/)]);
  });

  it('[FE-009] emits a self-contained script that runs in a browser', () => {
    const scripts = files.filter((file) => file.endsWith('.js'));
    expect(scripts).toHaveLength(1);
    const code = readFileSync(join(outDir, scripts[0]!), 'utf8');

    // Library mode keeps process.env.NODE_ENV unless it is defined, and browsers have no process.
    expect(code).not.toContain('process.env');
    // A script loaded with import() carries no integrity (R15).
    expect(code).not.toMatch(/\bimport\(/);
    expect(code).toContain('mf-academico');
  });
});
