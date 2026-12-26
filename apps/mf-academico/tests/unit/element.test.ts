import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { registerAcademicElement } from '../../src/element';
import { fakeShell, type FakeShell, type Session } from './fake-shell';

const student: Session = { usuarioId: 'u-1', nombre: 'Ana Prueba', roles: ['ESTUDIANTE'] };
const teacher: Session = { usuarioId: 'u-2', nombre: 'Luis Prueba', roles: ['DOCENTE'] };
const globals = window as unknown as { __shell?: FakeShell };

async function mount(): Promise<HTMLElement> {
  const element = document.createElement('mf-academico');
  document.body.appendChild(element);
  await vi.waitFor(() => expect(element.shadowRoot?.querySelector('h1')).toBeTruthy());
  return element;
}

// What the shell's historyBridge does: change the URL, then emit popstate.
function navigate(url: string): void {
  history.pushState(null, '', url);
  dispatchEvent(new PopStateEvent('popstate'));
}

describe('<mf-academico>', () => {
  beforeAll(() => registerAcademicElement());

  beforeEach(() => {
    history.replaceState(null, '', '/academico');
    // These tests are about composition: the data requests never settle.
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise<Response>(() => {})),
    );
  });

  afterEach(() => {
    document.body.replaceChildren();
    delete globals.__shell;
    vi.unstubAllGlobals();
  });

  it.each([student, teacher])(
    '[FE-022] renders the getSession() data of $roles inside an open shadowRoot',
    async (session) => {
      globals.__shell = fakeShell(session);

      const element = await mount();

      expect(element.shadowRoot?.textContent).toContain(session.nombre);
      expect(element.shadowRoot?.textContent).toContain(session.roles[0]);
      expect(element.textContent).toBe('');
    },
  );

  it('[FE-022] adopts its styles and adds nothing to document.head or document.body', async () => {
    globals.__shell = fakeShell(student);
    const head = document.head.innerHTML;

    const element = await mount();

    expect(element.shadowRoot?.adoptedStyleSheets).toHaveLength(1);
    expect(document.head.innerHTML).toBe(head);
    expect([...document.body.children]).toEqual([element]);
  });

  it('[FE-015] shows no user data and makes no requests without window.__shell', async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal('fetch', fetchSpy);

    const element = await mount();

    expect(element.shadowRoot?.querySelector('dl')).toBeNull();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('[FE-016] drops the user data before the session:ended handler returns', async () => {
    const shell = fakeShell(student);
    globals.__shell = shell;
    const element = await mount();
    expect(element.shadowRoot?.textContent).toContain('Ana Prueba');

    shell.end();

    // No await on purpose: the shell navigates to /sso right after notifying.
    expect(element.shadowRoot?.textContent).not.toContain('Ana Prueba');
  });

  it('[FE-016] shows the data when a session starts after mounting without one', async () => {
    const shell = fakeShell(null);
    globals.__shell = shell;
    const element = await mount();
    expect(element.shadowRoot?.querySelector('dl')).toBeNull();

    shell.start(student);

    expect(element.shadowRoot?.textContent).toContain('Ana Prueba');
  });

  it('[FE-016] keeps no copy of the ended session across route changes', async () => {
    const shell = fakeShell(student);
    globals.__shell = shell;
    const element = await mount();

    shell.end();
    navigate('/biblioteca');
    navigate('/academico');

    await vi.waitFor(() => expect(element.shadowRoot?.querySelector('main')).toBeTruthy());
    expect(element.shadowRoot?.textContent).not.toContain('Ana Prueba');
  });

  it('[FE-009] does not define the element twice', () => {
    const defined = customElements.get('mf-academico');

    expect(() => registerAcademicElement()).not.toThrow();
    expect(customElements.get('mf-academico')).toBe(defined);
  });

  it('[FE-017] unsubscribes and unmounts when removed', async () => {
    const shell = fakeShell(student);
    globals.__shell = shell;
    const element = await mount();
    expect(shell.handlers.size).toBe(1);

    element.remove();

    await vi.waitFor(() => expect(element.shadowRoot?.childNodes).toHaveLength(0));
    expect(shell.handlers.size).toBe(0);
  });

  it('[FE-017] renders the current route in a second element', async () => {
    globals.__shell = fakeShell(student);
    const first = await mount();
    first.remove();
    navigate('/biblioteca');
    navigate('/academico');

    const second = await mount();

    expect(second).not.toBe(first);
    expect(second.shadowRoot?.textContent).toContain('Ana Prueba');
  });

  it('[FE-013] mounts on a deep academic route without changing the URL', async () => {
    globals.__shell = fakeShell(student);
    history.replaceState(null, '', '/academico/una/ruta/profunda');

    const element = await mount();

    expect(element.shadowRoot?.textContent).toContain('Ana Prueba');
    expect(location.pathname).toBe('/academico/una/ruta/profunda');
  });

  it('[FE-014] follows the shared history and stays empty on foreign URLs', async () => {
    globals.__shell = fakeShell(student);
    const element = await mount();

    navigate('/biblioteca');
    await vi.waitFor(() => expect(element.shadowRoot?.querySelector('main')).toBeNull());
    expect(location.pathname).toBe('/biblioteca');

    const entries = history.length;
    navigate('/academico');
    await vi.waitFor(() => expect(element.shadowRoot?.textContent).toContain('Ana Prueba'));
    expect(history.length).toBe(entries + 1);
  });
});
