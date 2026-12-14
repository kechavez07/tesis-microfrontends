import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Apollo } from 'apollo-angular';
import { appConfig } from './app.config';
import { LibraryPage } from './library-page';

const URL_GRAPHQL = '/graphql/biblioteca';
const globals = window as unknown as { __shell?: unknown };

const book = {
  __typename: 'Libro',
  codigo: 'BIB-0001',
  titulo: 'Cien años de soledad',
  autor: 'Gabriel García Márquez',
  anio: 1967,
  categoria: 'Novela',
  ejemplares: 3,
  disponibles: 3,
};

const reservation = (estado: 'ACTIVA' | 'CANCELADA', id = 'r-1', titulo = book.titulo) => ({
  __typename: 'Reserva',
  id,
  estado,
  creadaEn: '2026-12-01T10:00:00Z',
  canceladaEn: estado === 'CANCELADA' ? '2026-12-02T11:30:00Z' : null,
  libro: { ...book, titulo },
});

describe('LibraryPage', () => {
  const student = { usuarioId: 'u-1', nombre: 'Ana Prueba', roles: ['ESTUDIANTE'] };
  let session: typeof student | null;
  let notify: () => void;

  beforeEach(() => {
    session = student;
    globals.__shell = {
      getSession: () => session,
      getCsrfToken: () => 'csrf-de-prueba',
      onSessionEvent: (handler: () => void) => {
        notify = handler;
        return () => undefined;
      },
    };
    TestBed.configureTestingModule({
      providers: [...appConfig.providers, provideHttpClientTesting()],
    });
  });

  afterEach(() => delete globals.__shell);

  it('[BIB-001] searches /graphql/biblioteca and shows the availability of each book', async () => {
    const fixture = TestBed.createComponent(LibraryPage);
    const backend = TestBed.inject(HttpTestingController);
    await fixture.whenStable();
    const page = fixture.nativeElement as HTMLElement;

    const input = page.querySelector<HTMLInputElement>('form[role="search"] input[type="search"]');
    expect(input, 'search input').not.toBeNull();
    input!.value = 'SOLEDAD';
    input!.dispatchEvent(new Event('input'));
    input!.form!.requestSubmit();

    const [search] = await vi.waitFor(() => {
      const found = backend.match(
        (request) =>
          request.url === URL_GRAPHQL &&
          (request.body as { variables?: { busqueda?: string } }).variables?.busqueda === 'SOLEDAD',
      );
      expect(found).toHaveLength(1);
      return found;
    });
    expect(search.request.method).toBe('POST');
    expect(search.request.withCredentials).toBe(true);
    expect(search.request.headers.get('X-CSRF-Token')).toBe('csrf-de-prueba');

    search.flush({
      data: { libros: { __typename: 'PaginaLibros', total: 1, elementos: [book] } },
    });

    await vi.waitFor(() => {
      expect(page.textContent).toContain('Cien años de soledad');
      expect(page.textContent).toContain('3 de 3 disponibles');
    });
  });

  async function open() {
    const fixture = TestBed.createComponent(LibraryPage);
    const backend = TestBed.inject(HttpTestingController);
    await fixture.whenStable();
    return { backend, page: fixture.nativeElement as HTMLElement };
  }

  async function operation(backend: HttpTestingController, name: string) {
    const [request] = await vi.waitFor(() => {
      const found = backend.match(
        ({ body }) => (body as { operationName: string }).operationName === name,
      );
      expect(found).toHaveLength(1);
      return found;
    });
    return request;
  }

  const emptyCatalogue = { libros: { __typename: 'PaginaLibros', total: 0, elementos: [] } };

  it('[BIB-001] says so when nothing matches, and a blank search asks for the whole catalogue', async () => {
    const { backend, page } = await open();
    (await operation(backend, 'Libros')).flush({ data: emptyCatalogue });
    await vi.waitFor(() => expect(page.textContent).toContain('No se encontraron libros'));

    const input = page.querySelector<HTMLInputElement>('input[type="search"]')!;
    input.value = '   ';
    input.form!.requestSubmit();

    const search = await operation(backend, 'Libros');
    expect((search.request.body as { variables: unknown }).variables).toEqual({
      busqueda: null,
      limite: 50,
    });
  });

  it('[BIB-001] shows a generic message, never the server one, when the search fails', async () => {
    const { backend, page } = await open();

    (await operation(backend, 'Libros')).flush({
      errors: [{ message: 'SQLSTATE[42P01]', extensions: { code: 'INTERNAL_SERVER_ERROR' } }],
    });

    await vi.waitFor(() =>
      expect(page.querySelector('[role="alert"]')?.textContent).toContain(
        'No se pudo completar la operación',
      ),
    );
    expect(page.textContent).not.toContain('SQLSTATE');
  });

  const catalogue = (disponibles: number) => ({
    data: {
      libros: { __typename: 'PaginaLibros', total: 1, elementos: [{ ...book, disponibles }] },
    },
  });

  function click(page: HTMLElement, label: string) {
    const button = page.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`);
    expect(button, label).not.toBeNull();
    button!.click();
  }

  const reserveLabel = 'Reservar Cien años de soledad';

  it('[BIB-003] reserves a book and refreshes its availability', async () => {
    const { backend, page } = await open();
    (await operation(backend, 'Libros')).flush(catalogue(3));
    await vi.waitFor(() => expect(page.textContent).toContain('3 de 3 disponibles'));

    click(page, reserveLabel);

    const reserve = await operation(backend, 'Reservar');
    expect((reserve.request.body as { variables: unknown }).variables).toEqual({
      codigoLibro: 'BIB-0001',
    });
    reserve.flush({ data: { reservar: reservation('ACTIVA') } });
    (await operation(backend, 'Libros')).flush(catalogue(2));

    await vi.waitFor(() => expect(page.textContent).toContain('2 de 3 disponibles'));
  });

  it.each([
    ['SIN_EJEMPLARES', 'No hay ejemplares disponibles'],
    ['LIMITE_RESERVAS', 'Se alcanzó el límite de reservas'],
  ])('[BIB-003] explains a rejected reservation (%s)', async (code, message) => {
    const { backend, page } = await open();
    (await operation(backend, 'Libros')).flush(catalogue(3));
    await vi.waitFor(() => expect(page.textContent).toContain('3 de 3 disponibles'));

    click(page, reserveLabel);
    (await operation(backend, 'Reservar')).flush({
      errors: [{ message: 'server text', extensions: { code } }],
    });

    await vi.waitFor(() =>
      expect(page.querySelector('[role="alert"]')?.textContent).toContain(message),
    );
    expect(page.textContent).not.toContain('server text');
  });

  it('[BIB-003] cannot reserve a book without copies', async () => {
    const { backend, page } = await open();
    (await operation(backend, 'Libros')).flush(catalogue(0));
    await vi.waitFor(() => expect(page.textContent).toContain('0 de 3 disponibles'));

    expect(
      page.querySelector<HTMLButtonElement>(`button[aria-label="${reserveLabel}"]`)?.disabled,
    ).toBe(true);
  });

  const reservations = (...list: ReturnType<typeof reservation>[]) => ({
    data: { misReservas: list },
  });

  const mine = (page: HTMLElement) =>
    page.querySelector('section[aria-label="Mis reservas"]')?.textContent ?? '';

  it('[BIB-006] lists the reservations of the caller under "Mis reservas"', async () => {
    const { backend, page } = await open();

    const list = await operation(backend, 'MisReservas');
    // No user id travels: the server answers for the token owner.
    expect((list.request.body as { variables: unknown }).variables).toEqual({ limite: 50 });
    list.flush(reservations(reservation('ACTIVA')));

    await vi.waitFor(() => expect(mine(page)).toContain('Cien años de soledad'));
    expect(mine(page)).toContain('ACTIVA');
  });

  it('[BIB-006] says so when there are no reservations', async () => {
    const { backend, page } = await open();

    (await operation(backend, 'MisReservas')).flush(reservations());

    await vi.waitFor(() => expect(mine(page)).toContain('No tienes reservas'));
  });

  const cancelLabel = 'Cancelar la reserva de Cien años de soledad';

  it('[BIB-007] cancels a reservation and shows the released copy', async () => {
    const { backend, page } = await open();
    (await operation(backend, 'Libros')).flush(catalogue(2));
    (await operation(backend, 'MisReservas')).flush(reservations(reservation('ACTIVA')));
    await vi.waitFor(() => expect(mine(page)).toContain('ACTIVA'));

    click(page, cancelLabel);

    const cancel = await operation(backend, 'CancelarReserva');
    expect((cancel.request.body as { variables: unknown }).variables).toEqual({ id: 'r-1' });
    cancel.flush({ data: { cancelarReserva: reservation('CANCELADA') } });
    (await operation(backend, 'Libros')).flush(catalogue(3));
    (await operation(backend, 'MisReservas')).flush(reservations(reservation('CANCELADA')));

    await vi.waitFor(() => expect(page.textContent).toContain('3 de 3 disponibles'));
    expect(mine(page)).toContain('CANCELADA');
    expect(mine(page)).toContain('Cancelada el');
    expect(page.querySelector(`button[aria-label="${cancelLabel}"]`)).toBeNull();
  });

  it('[BIB-007] reports a refused cancellation with a generic message', async () => {
    const { backend, page } = await open();
    (await operation(backend, 'MisReservas')).flush(reservations(reservation('ACTIVA')));
    await vi.waitFor(() => expect(mine(page)).toContain('ACTIVA'));

    click(page, cancelLabel);
    (await operation(backend, 'CancelarReserva')).flush({
      errors: [{ message: 'server text', extensions: { code: 'FORBIDDEN' } }],
    });

    await vi.waitFor(() =>
      expect(page.querySelector('[role="alert"]')?.textContent).toContain(
        'No se pudo completar la operación',
      ),
    );
  });

  function end() {
    session = null;
    notify();
  }

  function start() {
    session = student;
    notify();
  }

  it('[FE-016] clears books, reservations and the Apollo cache when the session ends', async () => {
    const { backend, page } = await open();
    (await operation(backend, 'Libros')).flush(catalogue(3));
    (await operation(backend, 'MisReservas')).flush(reservations(reservation('ACTIVA')));
    await vi.waitFor(() => expect(mine(page)).toContain('ACTIVA'));
    const cache = TestBed.inject(Apollo).client.cache;
    expect(JSON.stringify(cache.extract())).toContain(book.titulo);

    end();

    expect(page.textContent).not.toContain(book.titulo);
    await vi.waitFor(() => expect(JSON.stringify(cache.extract())).not.toContain(book.titulo));
  });

  it('[FE-016] ignores answers that arrive after the session ended', async () => {
    const { backend } = await open();
    const books = await operation(backend, 'Libros');
    const list = await operation(backend, 'MisReservas');

    end();

    expect(books.cancelled).toBe(true);
    expect(list.cancelled).toBe(true);
  });

  it('[FE-016] loads the data again when a session starts', async () => {
    const { backend, page } = await open();
    // Consume the first load, so only the reload can satisfy the expectation below.
    await operation(backend, 'Libros');
    await operation(backend, 'MisReservas');
    end();

    start();

    (await operation(backend, 'Libros')).flush(catalogue(3));
    await vi.waitFor(() => expect(page.textContent).toContain(book.titulo));
  });

  it('[BIB-001] drops the previous search when a new one starts', async () => {
    const { backend, page } = await open();
    const first = await operation(backend, 'Libros');

    const input = page.querySelector<HTMLInputElement>('input[type="search"]')!;
    input.value = 'soledad';
    input.form!.requestSubmit();

    await operation(backend, 'Libros');
    expect(first.cancelled).toBe(true);
  });
});
