import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import assets from '../../mediapipe.lock.json';

const createFromOptions = vi.hoisted(() => vi.fn());
vi.mock('@mediapipe/tasks-vision', () => ({ FaceDetector: { createFromOptions } }));

const fetchMock = vi.fn<typeof fetch>();
const scripts: HTMLScriptElement[] = [];
let scriptFails = false;

beforeEach(() => {
  vi.resetModules();
  scripts.length = 0;
  scriptFails = false;
  fetchMock.mockReset().mockImplementation(async () => new Response(new Uint8Array([1, 2, 3])));
  vi.stubGlobal('fetch', fetchMock);
  vi.spyOn(document.head, 'appendChild').mockImplementation((node) => {
    const script = node as HTMLScriptElement;
    scripts.push(script);
    queueMicrotask(() => script.dispatchEvent(new Event(scriptFails ? 'error' : 'load')));
    return node;
  });
  createFromOptions.mockReset().mockResolvedValue({ detectForVideo: () => ({ detections: [] }) });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  delete (globalThis as { Module?: unknown }).Module;
});

const load = async () => (await import('../../src/faceGuide')).createFaceGuide();
const file = (name: keyof typeof assets.files) =>
  `${import.meta.env.BASE_URL}mediapipe/${assets.version}/${name}`;

describe('MediaPipe local', () => {
  it('[FE-007] carga WASM, cargador y modelo del mismo origen, con integridad y sin CDN', async () => {
    await load();

    for (const name of ['vision_wasm_internal.wasm', 'blaze_face_short_range.tflite'] as const) {
      expect(fetchMock).toHaveBeenCalledWith(file(name), { integrity: assets.files[name] });
    }
    expect(scripts).toHaveLength(1);
    expect(scripts[0]!.getAttribute('src')).toBe(file('vision_wasm_internal.js'));
    expect(scripts[0]!.integrity).toBe(assets.files['vision_wasm_internal.js']);
    for (const value of Object.values(assets.files)) expect(value).toMatch(/^sha384-.{64}$/);

    const [fileset, options] = createFromOptions.mock.calls[0]!;
    // An empty loader path keeps the library from injecting a script without integrity.
    expect(fileset).toEqual({
      wasmLoaderPath: '',
      wasmBinaryPath: file('vision_wasm_internal.wasm'),
    });
    expect(options.baseOptions.modelAssetBuffer).toEqual(new Uint8Array([1, 2, 3]));
    expect(options.baseOptions).not.toHaveProperty('modelAssetPath');
    // The verified bytes are handed to the runtime, so it does not fetch the WASM again.
    const module = (globalThis as { Module?: { wasmBinary: ArrayBuffer } }).Module;
    expect(new Uint8Array(module!.wasmBinary)).toEqual(new Uint8Array([1, 2, 3]));
  });

  it('[FE-007] no inicia el detector si un archivo no pasa la integridad', async () => {
    fetchMock.mockRejectedValue(new TypeError('integrity mismatch'));

    await expect(load()).rejects.toThrow();

    expect(createFromOptions).not.toHaveBeenCalled();
  });

  it('[FE-007] no inicia el detector si el cargador es rechazado', async () => {
    scriptFails = true;

    await expect(load()).rejects.toThrow();

    expect(createFromOptions).not.toHaveBeenCalled();
  });

  it('[FE-007] reutiliza el detector ya cargado', async () => {
    const { createFaceGuide } = await import('../../src/faceGuide');

    await Promise.all([createFaceGuide(), createFaceGuide()]);

    expect(createFromOptions).toHaveBeenCalledTimes(1);
  });
});

describe('guía de encuadre (solo orienta, R7)', () => {
  const face = (originX: number, width: number) => ({
    boundingBox: { originX, originY: 100, width, height: width, angle: 0 },
    categories: [],
    keypoints: [],
  });

  it.each([
    ['sin rostro', [], /no se ve su rostro/i],
    ['dos rostros', [face(100, 200), face(350, 200)], /una sola persona/i],
    ['lejos', [face(280, 80)], /acérquese/i],
    ['demasiado cerca', [face(40, 560)], /aléjese/i],
    ['descentrado', [face(0, 220)], /centre/i],
    ['bien', [face(200, 240)], /bien encuadrado/i],
  ])('%s', async (_name, detections, expected) => {
    const { framingHint } = await import('../../src/faceGuide');

    expect(framingHint(detections, 640)).toMatch(expected);
  });
});
