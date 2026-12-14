import { afterEach, describe, expect, it, vi } from 'vitest';
import { createModuleLoader } from '../../src/loader';

const ENTRY = '/mf/academico/mf-academico.3f2a1c9b.js';
const INTEGRITY = `sha384-${'A'.repeat(64)}`;
const manifest = {
  nombre: 'academico',
  elemento: 'mf-academico',
  entry: ENTRY,
  integrity: INTEGRITY,
};

function setup({ body = manifest as unknown, status = 200, alreadyDefined = false } = {}) {
  const doc = document.implementation.createHTMLDocument();
  let define = () => {};
  const defined = new Promise<CustomElementConstructor>((resolve) => {
    define = () => resolve(class extends HTMLElement {});
  });
  const elements = {
    get: () => (alreadyDefined ? class extends HTMLElement {} : undefined),
    whenDefined: () => defined,
  };
  const fetch = vi.fn<typeof globalThis.fetch>(async () => Response.json(body, { status }));
  const loader = createModuleLoader({ document: doc, elements, fetch });
  const scripts = () => [...doc.querySelectorAll('script')];
  return { loader, fetch, scripts, define };
}

/** Waits until the loader has inserted its script. */
const inserted = (scripts: () => HTMLScriptElement[]) =>
  vi.waitFor(() => expect(scripts()).toHaveLength(1));

afterEach(() => vi.useRealTimers());

describe('cargador por manifiesto', () => {
  it.each([ENTRY, '/mf/academico/mf-academico.Bk_3x9-Q.js'])(
    '[FE-009] [FE-011] inserta el script con integrity para el entry válido %s',
    async (entry) => {
      const { loader, fetch, scripts, define } = setup({ body: { ...manifest, entry } });

      const result = loader.load('academico');
      await inserted(scripts);

      const [script] = scripts();
      expect(script?.type).toBe('module');
      expect(script?.getAttribute('src')).toBe(entry);
      expect(script?.getAttribute('integrity')).toBe(INTEGRITY);
      expect(fetch).toHaveBeenCalledWith('/mf/academico/manifest.json', { cache: 'no-cache' });
      define();
      await expect(result).resolves.toBe('ready');
    },
  );

  it('[FE-017] inserta el script una sola vez aunque el módulo se monte otra vez', async () => {
    const { loader, fetch, scripts, define } = setup();
    define();

    await loader.load('academico');
    await loader.load('academico');

    expect(scripts()).toHaveLength(1);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it.each([
    'https://otro.example/x.js',
    '//otro.example/mf/academico/a.3f2a1c9b.js',
    '/mf/biblioteca/a.3f2a1c9b.js',
    '/mf/academico/../biblioteca/a.3f2a1c9b.js',
    '/mf/academico/%2e%2e/biblioteca/a.3f2a1c9b.js',
    '/mf/academico\\..\\biblioteca\\a.3f2a1c9b.js',
    '/mf/academico/a.js',
    '/mf/academico/a.3f2a1c9b.js?x=1',
  ])('[FE-011] no inserta ningún script para el entry %s', async (entry) => {
    const { loader, scripts } = setup({ body: { ...manifest, entry } });

    await expect(loader.load('academico')).resolves.toBe('unavailable');
    expect(scripts()).toHaveLength(0);
  });

  it.each([
    ['un 404', { status: 404 }],
    ['un cuerpo que no es un objeto', { body: null }],
    ['un nombre ajeno', { body: { ...manifest, nombre: 'biblioteca' } }],
    ['un elemento ajeno', { body: { ...manifest, elemento: 'mf-biblioteca' } }],
    ['un integrity corto', { body: { ...manifest, integrity: 'sha384-AAAA' } }],
    ['un integrity sha256', { body: { ...manifest, integrity: `sha256-${'A'.repeat(64)}` } }],
    ['un elemento ya definido por otro código', { alreadyDefined: true }],
  ])('[FE-011] no inserta ningún script ante %s', async (_case, options) => {
    const { loader, scripts } = setup(options);

    await expect(loader.load('academico')).resolves.toBe('unavailable');
    expect(scripts()).toHaveLength(0);
  });

  it('[FE-011] queda no disponible si falla la red al pedir el manifiesto', async () => {
    const { loader, fetch, scripts } = setup();
    fetch.mockRejectedValueOnce(new TypeError('network'));

    await expect(loader.load('academico')).resolves.toBe('unavailable');
    expect(scripts()).toHaveLength(0);
  });

  it('[FE-010] queda no disponible si el script emite error, sin un segundo script', async () => {
    const { loader, scripts } = setup();

    const result = loader.load('academico');
    await inserted(scripts);
    scripts()[0]?.dispatchEvent(new Event('error'));

    await expect(result).resolves.toBe('unavailable');
    expect(scripts()).toHaveLength(1);
  });

  it('[FE-010] queda no disponible a los 10 s sin definición, y no antes', async () => {
    vi.useFakeTimers();
    const { loader } = setup();
    const settled = vi.fn();

    void loader.load('academico').then(settled);
    await vi.advanceTimersByTimeAsync(9_999);
    expect(settled).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);

    expect(settled).toHaveBeenCalledWith('unavailable');
  });
});
