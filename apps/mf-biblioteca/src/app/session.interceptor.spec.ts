import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { sessionInterceptor } from './session.interceptor';

const URL_GRAPHQL = '/graphql/biblioteca';
const globals = window as unknown as { __shell?: { getCsrfToken(): string | null } };

describe('sessionInterceptor', () => {
  let http: HttpClient;
  let backend: HttpTestingController;
  let listener: BroadcastChannel;
  let events: unknown[];

  beforeEach(() => {
    globals.__shell = { getCsrfToken: () => 'csrf-de-prueba' };
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([sessionInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpClient);
    backend = TestBed.inject(HttpTestingController);
    events = [];
    listener = new BroadcastChannel('auth');
    listener.onmessage = ({ data }) => events.push(data);
  });

  afterEach(() => {
    backend.verify();
    listener.close();
    delete globals.__shell;
  });

  function fail(status: number): void {
    http.post(URL_GRAPHQL, {}).subscribe({ error: () => undefined });
    backend.expectOne(URL_GRAPHQL).flush(null, { status, statusText: 'error' });
  }

  it('[FE-004] sends the cookie and the CSRF header', () => {
    http.post(URL_GRAPHQL, {}).subscribe();

    const { request } = backend.expectOne(URL_GRAPHQL);
    expect(request.withCredentials).toBe(true);
    expect(request.headers.get('X-CSRF-Token')).toBe('csrf-de-prueba');
  });

  it.each(['https://evil.example/x', '//evil.example/x', '/\\evil.example/x'])(
    'never sends the CSRF token to another origin (%s)',
    (url) => {
      http.get(url).subscribe();

      const { request } = backend.expectOne(url);
      expect(request.withCredentials).toBe(false);
      expect(request.headers.has('X-CSRF-Token')).toBe(false);
    },
  );

  it('makes no request without window.__shell', () => {
    delete globals.__shell;
    let failed = false;

    http.post(URL_GRAPHQL, {}).subscribe({ error: () => (failed = true) });

    backend.expectNone(URL_GRAPHQL);
    expect(failed).toBe(true);
  });

  it('[SES-010] publishes session:ended on the auth channel on 401', async () => {
    fail(401);

    await vi.waitFor(() => expect(events).toEqual([{ type: 'session:ended', reason: 'expired' }]));
  });

  it('[SES-010] does not end the session on 403', async () => {
    fail(403);
    new BroadcastChannel('auth').postMessage('sentinel');

    await vi.waitFor(() => expect(events).toEqual(['sentinel']));
  });

  it('never touches web storage', () => {
    const read = vi.spyOn(Storage.prototype, 'getItem');
    const write = vi.spyOn(Storage.prototype, 'setItem');

    fail(401);

    expect(read).not.toHaveBeenCalled();
    expect(write).not.toHaveBeenCalled();
    vi.restoreAllMocks();
  });
});
