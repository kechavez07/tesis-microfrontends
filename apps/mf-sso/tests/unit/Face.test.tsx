import { act, fireEvent, render, screen } from '@testing-library/react';
import { StrictMode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../../src/App';
import { createFaceGuide } from '../../src/faceGuide';

vi.mock('../../src/faceGuide', () => ({ createFaceGuide: vi.fn() }));

// Synthetic data only (R8, R12): the "frames" are a few bytes, never a face.
const CSRF = 'c'.repeat(32);
const NEW_CSRF = 'n'.repeat(32);
const NONCE = 'n0nce'.repeat(8);
const CHALLENGE_ID = '00000000-0000-4000-8000-00000000000c';

const json =
  (status: number, body: unknown, headers: Record<string, string> = {}) =>
  () =>
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json', ...headers },
    });
const noContent = () => new Response(null, { status: 204 });
const error = (status: number, code: string) => json(status, { error: code });
const challenge = json(201, {
  challenge_id: CHALLENGE_ID,
  nonce: NONCE,
  instruccion: 'Parpadear y luego sonreír',
  expira_en: '2030-01-01T00:01:00Z',
});
const session = (estado: 'ACTIVA' | 'PENDIENTE_ENROLAMIENTO', csrfToken = CSRF) =>
  json(200, {
    perfil: { usuarioId: '00000000-0000-4000-8000-000000000001', nombre: 'Ana' },
    roles: ['ESTUDIANTE'],
    csrfToken,
    estado,
    expiraInactividadEn: '2030-01-01T00:15:00Z',
    expiraAbsolutaEn: '2030-01-01T00:15:00Z',
  });

const LOGIN = 'POST /bff/auth/password';
const CHALLENGE = 'POST /bff/auth/face/challenge';
const VERIFY = 'POST /bff/auth/face/verify';
const ENROLL_CHALLENGE = 'POST /bff/auth/face/enroll/challenge';
const ENROLL = 'POST /bff/auth/face/enroll';

type Routes = Record<string, (() => Response)[]>;

/** Fake BFF by "METHOD url"; the last answer of a route repeats. */
function setup(routes: Routes) {
  const all: Routes = { 'GET /bff/session': [error(401, 'no_autenticado')], ...routes };
  const calls: { route: string; init: RequestInit }[] = [];
  vi.stubGlobal('fetch', async (input: RequestInfo, init: RequestInit = {}) => {
    const route = `${init.method ?? 'GET'} ${String(input)}`;
    calls.push({ route, init });
    const answers = all[route];
    if (!answers) throw new TypeError(`unexpected request: ${route}`);
    return (answers.length > 1 ? answers.shift()! : answers[0]!)();
  });
  const navigate = vi.fn<(url: string) => void>();
  const view = render(
    <StrictMode>
      <App navigate={navigate} />
    </StrictMode>,
  );
  const sent = (route: string) => calls.filter((call) => call.route === route);
  return { calls, sent, navigate, view };
}

const stopped: number[] = [];
const getUserMedia = vi.fn<(constraints: MediaStreamConstraints) => Promise<MediaStream>>();
let streams = 0;
let liveStreams = new Set<number>();

function fakeStream() {
  const id = ++streams;
  liveStreams.add(id);
  return {
    getTracks: () => [
      {
        stop: () => {
          stopped.push(id);
          liveStreams.delete(id);
        },
      },
    ],
  } as unknown as MediaStream;
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  streams = 0;
  liveStreams = new Set();
  stopped.length = 0;
  getUserMedia.mockReset().mockImplementation(async () => fakeStream());
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: { getUserMedia },
  });
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue();
  vi.spyOn(HTMLVideoElement.prototype, 'videoWidth', 'get').mockReturnValue(640);
  vi.spyOn(HTMLVideoElement.prototype, 'videoHeight', 'get').mockReturnValue(480);
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
    drawImage: vi.fn(),
  } as unknown as CanvasRenderingContext2D);
  let frame = 0;
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (callback) {
    callback(new Blob([`synthetic-${frame++}`], { type: 'image/jpeg' }));
  });
  vi.mocked(createFaceGuide).mockResolvedValue({
    hint: () => 'Rostro bien encuadrado.',
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const advance = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

async function reachFaceStep(routes: Routes) {
  const context = setup({ [LOGIN]: [json(200, { siguiente_factor: 'FACE' })], ...routes });
  fireEvent.change(screen.getByLabelText(/correo/i), { target: { value: 'ana@example.test' } });
  fireEvent.change(screen.getByLabelText('Contraseña'), { target: { value: 'clave-ficticia' } });
  fireEvent.click(screen.getByRole('button', { name: /continuar/i }));
  await screen.findByRole('heading', { name: /rostro/i });
  return context;
}

async function capture() {
  const start = await screen.findByRole('button', { name: /comenzar/i });
  await vi.waitFor(() => expect(start).toBeEnabled());
  fireEvent.click(start);
  await advance(10_000);
}

const form = (init: RequestInit | undefined) => init?.body as FormData;

describe('login con rostro', () => {
  it('[BIO-004] envía 8–15 fotogramas JPEG por multipart y activa la sesión', async () => {
    const { calls, sent, navigate } = await reachFaceStep({
      [CHALLENGE]: [challenge],
      [VERIFY]: [noContent],
      'GET /bff/session': [error(401, 'no_autenticado'), error(401, 'x'), session('ACTIVA')],
    });

    await capture();

    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith('/'));
    const [verify] = sent(VERIFY);
    expect(sent(VERIFY)).toHaveLength(1);
    expect(verify!.init.credentials).toBe('include');
    // The browser sets the multipart boundary; a fixed Content-Type would break it.
    expect(new Headers(verify!.init.headers).has('Content-Type')).toBe(false);
    const body = form(verify!.init);
    expect([...new Set(body.keys())]).toEqual(['challenge_id', 'nonce', 'frames']);
    expect(body.get('challenge_id')).toBe(CHALLENGE_ID);
    expect(body.get('nonce')).toBe(NONCE);
    const frames = body.getAll('frames') as File[];
    expect(frames.length).toBeGreaterThanOrEqual(8);
    expect(frames.length).toBeLessThanOrEqual(15);
    expect(frames.every((frame) => frame.type === 'image/jpeg')).toBe(true);
    // R6: the images never go through GraphQL.
    expect(calls.some(({ route }) => route.includes('/graphql'))).toBe(false);
  });

  it('[BIO-004] si no puede leer la sesión tras verificar permite reintentar la lectura', async () => {
    const down = error(502, 'error_interno');
    const { sent, navigate } = await reachFaceStep({
      [CHALLENGE]: [challenge],
      [VERIFY]: [noContent],
      'GET /bff/session': [error(401, 'x'), error(401, 'x'), down, session('ACTIVA')],
    });
    await capture();

    fireEvent.click(await screen.findByRole('button', { name: /reintentar/i }));

    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith('/'));
    // Only the session is read again: the face was already verified.
    expect(sent(VERIFY)).toHaveLength(1);
  });

  it('[BIO-004] pide el reto al comenzar y muestra la instrucción del servidor', async () => {
    const { sent } = await reachFaceStep({ [CHALLENGE]: [challenge], [VERIFY]: [noContent] });
    const start = await screen.findByRole('button', { name: /comenzar/i });
    expect(sent(CHALLENGE)).toHaveLength(0);

    await vi.waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);

    expect(await screen.findByText('Parpadear y luego sonreír')).toBeInTheDocument();
    expect(getUserMedia).toHaveBeenCalledWith(
      expect.objectContaining({ audio: false, video: expect.anything() }),
    );
  });

  it('[BIO-007] no guarda ni registra las imágenes y apaga la cámara al terminar', async () => {
    const write = vi.spyOn(Storage.prototype, 'setItem');
    const logs = (['log', 'info', 'warn', 'error', 'debug'] as const).map((level) =>
      vi.spyOn(console, level),
    );
    const { navigate } = await reachFaceStep({
      [CHALLENGE]: [challenge],
      [VERIFY]: [noContent],
      'GET /bff/session': [error(401, 'x'), error(401, 'x'), session('ACTIVA')],
    });

    await capture();
    await vi.waitFor(() => expect(navigate).toHaveBeenCalled());

    expect(write).not.toHaveBeenCalled();
    for (const log of logs) expect(log).not.toHaveBeenCalled();
  });

  it('[BIO-007] salir hacia TOTP durante la captura apaga la cámara y no envía nada', async () => {
    const { sent } = await reachFaceStep({ [CHALLENGE]: [challenge], [VERIFY]: [noContent] });
    const start = await screen.findByRole('button', { name: /comenzar/i });
    await vi.waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);
    await screen.findByText('Parpadear y luego sonreír');

    fireEvent.click(screen.getByRole('button', { name: /usar código/i }));
    await advance(10_000);

    expect(screen.getByLabelText(/código/i)).toBeInTheDocument();
    expect(sent(VERIFY)).toHaveLength(0);
    expect(liveStreams.size).toBe(0);
  });

  it('[BIO-005] un 401 muestra un mensaje genérico y permite reintentar con otro reto', async () => {
    const { sent, navigate } = await reachFaceStep({
      [CHALLENGE]: [challenge],
      [VERIFY]: [error(401, 'verificacion_no_superada')],
    });

    await capture();

    expect(await screen.findByRole('alert')).toHaveTextContent('Verificación no superada.');
    expect(screen.queryByText(/pad|gesto|vida|calidad|coinciden/i)).not.toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
    await capture();
    expect(sent(CHALLENGE)).toHaveLength(2);
  });

  it('[BIO-005] un 409 da el mismo mensaje genérico', async () => {
    await reachFaceStep({ [CHALLENGE]: [challenge], [VERIFY]: [error(409, 'reto_invalido')] });

    await capture();

    expect(await screen.findByRole('alert')).toHaveTextContent('Verificación no superada.');
  });

  it('[BIO-010] con la biometría deshabilitada pasa a TOTP', async () => {
    await reachFaceStep({
      [CHALLENGE]: [challenge],
      [VERIFY]: [json(401, { error: 'verificacion_no_superada', siguiente_factor: 'TOTP' })],
    });

    await capture();

    expect(await screen.findByLabelText(/código/i)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent(/código de autenticación/i);
    expect(liveStreams.size).toBe(0);
  });

  it('[BIO-009] un 429 pide esperar los segundos de Retry-After y deja TOTP disponible', async () => {
    const { sent } = await reachFaceStep({
      [CHALLENGE]: [json(429, { error: 'intente_mas_tarde' }, { 'Retry-After': '30' })],
    });

    await capture();

    expect(await screen.findByRole('alert')).toHaveTextContent(/30 segundos/);
    expect(sent(VERIFY)).toHaveLength(0);
    expect(screen.getByRole('button', { name: /usar código/i })).toBeEnabled();
  });

  it('un reto sin presesión vigente vuelve al inicio de sesión', async () => {
    await reachFaceStep({ [CHALLENGE]: [error(401, 'no_autenticado')] });

    await capture();

    expect(await screen.findByLabelText(/correo/i)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent(/inicie sesión de nuevo/i);
    expect(liveStreams.size).toBe(0);
  });

  it('[BIO-028] con el rostro no permitido ofrece TOTP sin explicar el motivo', async () => {
    await reachFaceStep({ [CHALLENGE]: [error(403, 'prohibido')] });

    await capture();

    expect(await screen.findByLabelText(/código/i)).toBeInTheDocument();
  });

  it('si el video no arranca avisa en vez de quedarse en blanco', async () => {
    vi.mocked(HTMLMediaElement.prototype.play).mockRejectedValue(new Error('blocked'));

    await reachFaceStep({});

    expect(await screen.findByRole('alert')).toHaveTextContent(/no se pudo acceder a la cámara/i);
    expect(screen.queryByRole('button', { name: /comenzar/i })).not.toBeInTheDocument();
  });

  it('sin permiso de cámara lo dice, no pide reto y deja TOTP disponible', async () => {
    getUserMedia.mockRejectedValue(new DOMException('denied', 'NotAllowedError'));
    const { sent } = await reachFaceStep({});

    expect(await screen.findByRole('alert')).toHaveTextContent(/no se pudo acceder a la cámara/i);
    expect(screen.queryByRole('button', { name: /comenzar/i })).not.toBeInTheDocument();
    expect(sent(CHALLENGE)).toHaveLength(0);
    expect(screen.getByRole('button', { name: /usar código/i })).toBeEnabled();
  });

  it('[FE-007] muestra la guía de encuadre de MediaPipe', async () => {
    await reachFaceStep({});

    await screen.findByRole('button', { name: /comenzar/i });
    await advance(1_000);

    expect(await screen.findByText('Rostro bien encuadrado.')).toBeInTheDocument();
  });

  it('[FE-007] si MediaPipe no carga, la captura sigue: decide el servidor (R7)', async () => {
    vi.mocked(createFaceGuide).mockRejectedValue(new Error('integrity mismatch'));
    const { sent } = await reachFaceStep({ [CHALLENGE]: [challenge], [VERIFY]: [noContent] });

    await capture();

    await vi.waitFor(() => expect(sent(VERIFY)).toHaveLength(1));
  });
});

describe('registro del rostro', () => {
  const CONDITIONS = 'GET /bff/auth/condiciones';
  const ACCEPT = 'POST /bff/auth/condiciones/aceptacion';
  const pending = (routes: Routes): Routes => ({
    'GET /bff/session': [session('PENDIENTE_ENROLAMIENTO')],
    [CONDITIONS]: [json(200, { version: 'v1', texto: 'Condiciones ficticias' })],
    [ACCEPT]: [noContent],
    ...routes,
  });

  async function accept() {
    await screen.findByText('Condiciones ficticias');
    fireEvent.click(screen.getByRole('button', { name: /aceptar/i }));
    await screen.findByRole('button', { name: /comenzar/i });
  }

  it('[BIO-013] no pide la cámara hasta que se aceptan las condiciones', async () => {
    setup(pending({}));
    await screen.findByText('Condiciones ficticias');
    await advance(1_000);
    expect(getUserMedia).not.toHaveBeenCalled();

    await accept();

    expect(getUserMedia).toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: /usar código/i })).not.toBeInTheDocument();
  });

  it('[BIO-004] enrola con X-CSRF-Token y navega al shell ya activo', async () => {
    const context = setup(
      pending({
        'GET /bff/session': [session('PENDIENTE_ENROLAMIENTO')],
        [ENROLL_CHALLENGE]: [challenge],
        [ENROLL]: [json(201, { resultado: 'ENROLADO' })],
      }),
    );
    await accept();
    const sessionReads = context.sent('GET /bff/session').length;
    vi.stubGlobal(
      'fetch',
      ((original) => (input: RequestInfo, init?: RequestInit) =>
        input === '/bff/session'
          ? Promise.resolve(session('ACTIVA', NEW_CSRF)())
          : original(input, init))(fetch),
    );

    await capture();

    await vi.waitFor(() => expect(context.navigate).toHaveBeenCalledWith('/'));
    expect(sessionReads).toBeGreaterThan(0);
    for (const route of [ENROLL_CHALLENGE, ENROLL]) {
      const [call] = context.sent(route);
      expect(new Headers(call!.init.headers).get('X-CSRF-Token')).toBe(CSRF);
    }
    expect(form(context.sent(ENROLL)[0]!.init).getAll('frames').length).toBeGreaterThanOrEqual(8);
    expect(liveStreams.size).toBe(0);
  });

  it('[BIO-005] un 422 muestra un mensaje genérico y permite reintentar', async () => {
    const { navigate } = setup(
      pending({
        [ENROLL_CHALLENGE]: [challenge],
        [ENROLL]: [error(422, 'enrolamiento_no_superado')],
      }),
    );
    await accept();

    await capture();

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo registrar el rostro.');
    expect(screen.getByRole('button', { name: /comenzar/i })).toBeEnabled();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('un 503 en el reto pide reintentar más tarde', async () => {
    setup(pending({ [ENROLL_CHALLENGE]: [error(503, 'intente_mas_tarde')] }));
    await accept();

    await capture();

    expect(await screen.findByRole('alert')).toHaveTextContent(/inténtelo de nuevo/i);
  });

  it('un 401 termina la sesión, apaga la cámara y vuelve al login', async () => {
    setup(pending({ [ENROLL_CHALLENGE]: [error(401, 'no_autenticado')] }));
    await accept();

    await capture();

    expect(await screen.findByLabelText(/correo/i)).toBeInTheDocument();
    expect(liveStreams.size).toBe(0);
  });
});
