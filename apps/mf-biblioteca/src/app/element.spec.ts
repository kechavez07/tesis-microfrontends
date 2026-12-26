import { registerLibraryElement } from './element';

type Session = { usuarioId: string; nombre: string; roles: string[] };
type Handler = (
  event:
    { type: 'session:ended'; reason: 'expired' } | { type: 'session:started'; roles: string[] },
) => void;

// Minimal stand-in for window.__shell (contracts/shell-api.md).
function fakeShell(initial: Session | null) {
  let session = initial;
  const handlers = new Set<Handler>();
  return {
    handlers,
    getSession: () => session,
    getCsrfToken: () => 'csrf-de-prueba',
    onSessionEvent: (handler: Handler) => {
      handlers.add(handler);
      return () => void handlers.delete(handler);
    },
    start: (next: Session) => {
      session = next;
      handlers.forEach((handler) => handler({ type: 'session:started', roles: next.roles }));
    },
    end: () => {
      session = null;
      handlers.forEach((handler) => handler({ type: 'session:ended', reason: 'expired' }));
    },
  };
}

const student: Session = { usuarioId: 'u-1', nombre: 'Ana Prueba', roles: ['ESTUDIANTE'] };
const globals = window as unknown as { __shell?: ReturnType<typeof fakeShell> };

async function mount(): Promise<HTMLElement> {
  const element = document.createElement('mf-biblioteca');
  document.body.appendChild(element);
  await vi.waitFor(() => expect(element.shadowRoot?.querySelector('h1')).toBeTruthy());
  return element;
}

describe('<mf-biblioteca>', () => {
  beforeAll(() => registerLibraryElement());

  beforeEach(() => {
    history.replaceState(null, '', '/biblioteca');
    // These tests are about composition: data requests stay pending.
    vi.stubGlobal('fetch', () => new Promise<Response>(() => undefined));
  });

  // What the shell's historyBridge does: change the URL, then emit popstate.
  function navigate(url: string): void {
    history.pushState(null, '', url);
    dispatchEvent(new PopStateEvent('popstate'));
  }

  afterEach(() => {
    document.body.replaceChildren();
    delete globals.__shell;
    vi.unstubAllGlobals();
  });

  it('[FE-022] renders the getSession() data inside an open shadowRoot', async () => {
    globals.__shell = fakeShell(student);

    const element = await mount();

    expect(element.shadowRoot?.textContent).toContain('Ana Prueba');
    expect(element.shadowRoot?.textContent).toContain('ESTUDIANTE');
    expect(element.textContent).toBe('');
  });

  it('[FE-015] shows no user data without window.__shell', async () => {
    const element = await mount();

    expect(element.shadowRoot?.querySelector('dl')).toBeNull();
  });

  it('[FE-016] drops the user data before the session:ended handler returns', async () => {
    const shell = fakeShell(student);
    globals.__shell = shell;
    const element = await mount();

    shell.end();

    // No await on purpose: the shell navigates to /sso right after notifying.
    expect(element.shadowRoot?.textContent).not.toContain('Ana Prueba');
  });

  it('[FE-016] shows the data again when a session starts', async () => {
    const shell = fakeShell(null);
    globals.__shell = shell;
    const element = await mount();

    shell.start(student);

    expect(element.shadowRoot?.textContent).toContain('Ana Prueba');
  });

  it('[FE-022] adds nothing to document.head or document.body besides itself', async () => {
    globals.__shell = fakeShell(student);
    const head = document.head.innerHTML;

    const element = await mount();

    expect(document.head.innerHTML).toBe(head);
    expect([...document.body.children]).toEqual([element]);
  });

  it('[FE-013] mounts on a deep library route without changing the URL', async () => {
    globals.__shell = fakeShell(student);
    history.replaceState(null, '', '/biblioteca/una/ruta/profunda');

    const element = await mount();

    expect(element.shadowRoot?.textContent).toContain('Ana Prueba');
    expect(location.pathname).toBe('/biblioteca/una/ruta/profunda');
  });

  it('[FE-014] follows the shared history and stays empty on foreign URLs', async () => {
    globals.__shell = fakeShell(student);
    const element = await mount();

    navigate('/academico/cursos');
    await vi.waitFor(() => expect(element.shadowRoot?.querySelector('main')).toBeNull());
    expect(location.pathname).toBe('/academico/cursos');

    const entries = history.length;
    navigate('/biblioteca');
    await vi.waitFor(() => expect(element.shadowRoot?.textContent).toContain('Ana Prueba'));
    expect(history.length).toBe(entries + 1);
  });

  it('[FE-017] renders the current route in a second element', async () => {
    globals.__shell = fakeShell(student);
    const first = await mount();
    first.remove();
    navigate('/academico');
    navigate('/biblioteca/otra');

    const second = await mount();

    expect(second.shadowRoot?.textContent).toContain('Ana Prueba');
    expect(location.pathname).toBe('/biblioteca/otra');
  });

  it('[FE-017] unsubscribes from session events when removed', async () => {
    const shell = fakeShell(student);
    globals.__shell = shell;
    const element = await mount();
    expect(shell.handlers.size).toBe(1);

    element.remove();

    await vi.waitFor(() => expect(shell.handlers.size).toBe(0));
  });
});
