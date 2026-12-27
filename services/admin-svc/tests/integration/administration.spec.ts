import {
  authUser,
  type Platform,
  REQUEST_ID,
  startPlatform,
  TEMPORARY_PASSWORD,
  USER_ID,
} from '../support/platform';

const LIST = '{ usuarios { total elementos { email nombreCompleto rol estado } } }';
const CREATE = `mutation ($entrada: EntradaUsuario!) {
  crearUsuario(entrada: $entrada) { passwordTemporal usuario { id rol estado } }
}`;
const CHANGE_ROLE = `mutation ($id: ID!, $rol: Rol!) {
  cambiarRol(usuarioId: $id, rol: $rol) { id rol }
}`;
const DEACTIVATE = `mutation ($id: ID!) { desactivarUsuario(usuarioId: $id) { id estado } }`;

const ENTRY = {
  email: 'nuevo@universidad.test',
  nombreCompleto: 'Usuario Nuevo',
  rol: 'ESTUDIANTE',
};

const failure = (code: string, message: string) => [{ message, extensions: { code } }];

describe('user administration (ADR-0020)', () => {
  let platform: Platform;
  let admin: string;

  beforeEach(async () => {
    platform = await startPlatform();
    admin = await platform.token();
  });

  afterEach(async () => {
    await platform.close();
  });

  const errorsOf = (body: { errors?: { message: string; extensions: unknown }[] }) =>
    body.errors?.map(({ message, extensions }) => ({ message, extensions }));

  const exchanges = () =>
    platform.bff.calls.filter((call) => call.path === '/internal/token/intercambio');
  const revocations = () =>
    platform.bff.calls.filter((call) => call.path === '/internal/sesiones/revocacion');

  it('[ADM-001] lists users through auth-svc with an exchanged token', async () => {
    const response = await platform.graphql(admin, LIST);

    expect(response.body.data.usuarios).toEqual({
      total: 1,
      elementos: [
        {
          email: 'estudiante.segundo.b@universidad.test',
          nombreCompleto: 'Estudiante Segundo B',
          rol: 'ESTUDIANTE',
          estado: 'ACTIVO',
        },
      ],
    });
    expect(exchanges()).toEqual([
      expect.objectContaining({
        method: 'POST',
        authorization: `Bearer ${admin}`,
        requestId: REQUEST_ID,
        body: { aud: 'auth-svc' },
      }),
    ]);
    expect(platform.auth.calls).toEqual([
      expect.objectContaining({
        method: 'GET',
        path: '/admin/usuarios?limite=20&desplazamiento=0',
        authorization: 'Bearer exchanged-token',
        requestId: REQUEST_ID,
      }),
    ]);
  });

  it.each(['limite: 0', 'limite: 101', 'desplazamiento: -1'])(
    '[ADM-001] rejects %s without asking auth-svc',
    async (argument) => {
      const response = await platform.graphql(admin, `{ usuarios(${argument}) { total } }`);

      expect(errorsOf(response.body)).toEqual(failure('BAD_USER_INPUT', 'Solicitud no válida'));
      expect(platform.auth.calls).toEqual([]);
    },
  );

  it.each(['ESTUDIANTE', 'DOCENTE'])(
    '[ADM-002] forbids every operation to %s without calling anyone',
    async (role) => {
      const bearer = await platform.token([role]);
      const operations: [string, Record<string, unknown>?][] = [
        [LIST],
        [CREATE, { entrada: ENTRY }],
        [CHANGE_ROLE, { id: USER_ID, rol: 'DOCENTE' }],
        [DEACTIVATE, { id: USER_ID }],
      ];

      for (const [query, variables] of operations) {
        const response = await platform.graphql(bearer, query, variables);

        expect(errorsOf(response.body)).toEqual(failure('FORBIDDEN', 'Operación no permitida'));
      }
      expect(exchanges()).toEqual([]);
      expect(revocations()).toEqual([]);
      expect(platform.auth.calls).toEqual([]);
    },
  );

  it('[ADM-003] creates the user in auth-svc and returns the temporary password', async () => {
    platform.replies.auth = () => ({
      status: 201,
      body: { usuario: authUser(), password_temporal: TEMPORARY_PASSWORD },
    });

    const response = await platform.graphql(admin, CREATE, { entrada: ENTRY });

    expect(response.body.data.crearUsuario).toEqual({
      passwordTemporal: TEMPORARY_PASSWORD,
      usuario: { id: USER_ID, rol: 'ESTUDIANTE', estado: 'ACTIVO' },
    });
    expect(platform.auth.calls).toEqual([
      expect.objectContaining({
        method: 'POST',
        path: '/admin/usuarios',
        authorization: 'Bearer exchanged-token',
        body: {
          email: 'nuevo@universidad.test',
          nombre_completo: 'Usuario Nuevo',
          rol: 'ESTUDIANTE',
        },
      }),
    ]);
  });

  it.each([
    [409, 'email_en_uso', 'EMAIL_EN_USO', 'El correo ya está registrado'],
    [400, 'solicitud_invalida', 'BAD_USER_INPUT', 'Solicitud no válida'],
    [500, 'error_interno', 'INTERNAL_SERVER_ERROR', 'Error interno'],
  ])('[ADM-004] maps a %i from auth-svc to %s', async (status, error, code, message) => {
    platform.replies.auth = () => ({ status, body: { error } });

    const response = await platform.graphql(admin, CREATE, { entrada: ENTRY });

    expect(response.status).toBe(200);
    expect(errorsOf(response.body)).toEqual(failure(code, message));
  });

  it.each([
    ['an email without @', { email: 'sin-arroba' }],
    ['an email over 254 characters', { email: `${'a'.repeat(250)}@x.test` }],
    ['an empty name', { nombreCompleto: '' }],
    ['a name over 150 characters', { nombreCompleto: 'a'.repeat(151) }],
  ])('[ADM-004] rejects %s without asking auth-svc', async (_case, change) => {
    const response = await platform.graphql(admin, CREATE, { entrada: { ...ENTRY, ...change } });

    expect(errorsOf(response.body)).toEqual(failure('BAD_USER_INPUT', 'Solicitud no válida'));
    expect(platform.auth.calls).toEqual([]);
  });

  it('[ADM-005] changes the role and then revokes the sessions', async () => {
    platform.replies.auth = () => ({
      status: 200,
      body: { usuario: authUser({ rol: 'DOCENTE' }), rol_cambiado: true },
    });

    const response = await platform.graphql(admin, CHANGE_ROLE, { id: USER_ID, rol: 'DOCENTE' });

    expect(response.body.data.cambiarRol).toEqual({ id: USER_ID, rol: 'DOCENTE' });
    expect(platform.auth.calls).toEqual([
      expect.objectContaining({
        method: 'PUT',
        path: `/admin/usuarios/${USER_ID}/rol`,
        body: { rol: 'DOCENTE' },
      }),
    ]);
    expect(platform.replies.order).toEqual(['auth-svc:PUT', 'bff:revocation']);
    expect(revocations()).toEqual([
      expect.objectContaining({
        authorization: `Bearer ${admin}`,
        requestId: REQUEST_ID,
        body: { usuario_id: USER_ID },
      }),
    ]);
  });

  it('[ADM-005] does not revoke when the role is the same', async () => {
    platform.replies.auth = () => ({
      status: 200,
      body: { usuario: authUser(), rol_cambiado: false },
    });

    const response = await platform.graphql(admin, CHANGE_ROLE, {
      id: USER_ID,
      rol: 'ESTUDIANTE',
    });

    expect(response.body.data.cambiarRol).toEqual({ id: USER_ID, rol: 'ESTUDIANTE' });
    expect(revocations()).toEqual([]);
  });

  it('[ADM-006] suspends the user first and revokes the sessions after', async () => {
    platform.replies.auth = () => ({ status: 200, body: authUser({ estado: 'SUSPENDIDO' }) });

    const response = await platform.graphql(admin, DEACTIVATE, { id: USER_ID });

    expect(response.body.data.desactivarUsuario).toEqual({ id: USER_ID, estado: 'SUSPENDIDO' });
    expect(platform.auth.calls[0]?.path).toBe(`/admin/usuarios/${USER_ID}/desactivacion`);
    expect(platform.replies.order).toEqual(['auth-svc:POST', 'bff:revocation']);
  });

  it('[ADM-006] answers NOT_FOUND for an unknown user and revokes nothing', async () => {
    platform.replies.auth = () => ({ status: 404, body: { error: 'no_encontrado' } });

    const response = await platform.graphql(admin, DEACTIVATE, { id: USER_ID });

    expect(errorsOf(response.body)).toEqual(failure('NOT_FOUND', 'Recurso no encontrado'));
    expect(revocations()).toEqual([]);
  });

  it('[ADM-006] never lets the user id escape its path segment', async () => {
    const response = await platform.graphql(admin, DEACTIVATE, { id: '../usuarios' });

    expect(errorsOf(response.body)).toEqual(failure('BAD_USER_INPUT', 'Solicitud no válida'));
    expect(platform.auth.calls).toEqual([]);
  });

  it('[ADM-005] never lets the user id of cambiarRol escape its path segment', async () => {
    const response = await platform.graphql(admin, CHANGE_ROLE, {
      id: '../usuarios',
      rol: 'DOCENTE',
    });

    expect(errorsOf(response.body)).toEqual(failure('BAD_USER_INPUT', 'Solicitud no válida'));
    expect(exchanges()).toEqual([]);
    expect(platform.auth.calls).toEqual([]);
    expect(revocations()).toEqual([]);
  });

  it.each<[string, string, Record<string, unknown>?]>([
    ['usuarios', LIST, undefined],
    ['desactivarUsuario', DEACTIVATE, { id: USER_ID }],
  ])(
    'R4 %s does not follow a redirect from auth-svc with the token',
    async (_operation, query, variables) => {
      // Same origin: fetch would keep Authorization if it followed it. The target answers well.
      platform.replies.auth = (call) =>
        call.path === '/redirected'
          ? { status: 200, body: { elementos: [], total: 0, ...authUser() } }
          : { status: 302, headers: { Location: '/redirected' } };

      const response = await platform.graphql(admin, query, variables);

      expect(errorsOf(response.body)).toEqual(failure('INTERNAL_SERVER_ERROR', 'Error interno'));
      expect(platform.auth.calls.map((call) => call.path)).not.toContain('/redirected');
      expect(platform.auth.calls).toHaveLength(1);
      expect(revocations()).toEqual([]);
    },
  );

  it('[ADM-007] reports a failed revocation and succeeds when repeated', async () => {
    platform.replies.auth = () => ({ status: 200, body: authUser({ estado: 'SUSPENDIDO' }) });
    platform.replies.revocation = () => ({ status: 503 });

    const first = await platform.graphql(admin, DEACTIVATE, { id: USER_ID });
    platform.replies.revocation = () => ({ status: 204 });
    const second = await platform.graphql(admin, DEACTIVATE, { id: USER_ID });

    expect(errorsOf(first.body)).toEqual(failure('INTERNAL_SERVER_ERROR', 'Error interno'));
    expect(second.body.data.desactivarUsuario.estado).toBe('SUSPENDIDO');
    expect(revocations()).toHaveLength(2);
  });

  it('[ADM-008] never writes the temporary password or any token to the log', async () => {
    platform.replies.auth = () => ({
      status: 201,
      body: { usuario: authUser(), password_temporal: TEMPORARY_PASSWORD },
    });

    const response = await platform.graphql(admin, CREATE, { entrada: ENTRY });

    expect(response.body.data.crearUsuario.passwordTemporal).toBe(TEMPORARY_PASSWORD);
    const log = platform.lines.join('\n');
    expect(log).toContain(REQUEST_ID);
    for (const secret of [TEMPORARY_PASSWORD, admin, 'exchanged-token', ENTRY.email]) {
      expect(log).not.toContain(secret);
    }
  });

  it('[ADM-010] hides an unexpected failure and logs it with the correlation_id', async () => {
    platform.replies.auth = () => ({ status: 200, raw: 'SECRETO-PRUEBA' });

    const response = await platform.graphql(admin, LIST);

    expect(response.status).toBe(200);
    expect(response.body.errors).toEqual([
      {
        message: 'Error interno',
        path: ['usuarios'],
        extensions: { code: 'INTERNAL_SERVER_ERROR' },
      },
    ]);
    expect(JSON.stringify(response.body)).not.toContain('SECRETO-PRUEBA');
    const entry = platform.lines
      .map((line) => JSON.parse(line) as Record<string, unknown>)
      .find((line) => line.error_class !== undefined);
    expect(entry).toMatchObject({
      level: 'error',
      correlation_id: REQUEST_ID,
      error_class: 'SyntaxError',
    });
    expect(platform.lines.join('\n')).not.toContain('SECRETO-PRUEBA');
    expect(platform.lines.join('\n')).not.toContain(admin);
  });

  it('[ADM-010] uses the catalogue for an operation outside the schema', async () => {
    const response = await platform.graphql(admin, '{ usuarios { passwordHash } }');

    expect(response.body.errors).toEqual([
      { message: 'Solicitud no válida', extensions: { code: 'BAD_USER_INPUT' } },
    ]);
  });

  it('[ADM-010] answers an invalid variable as a GraphQL error with status 200', async () => {
    const response = await platform.graphql(admin, CHANGE_ROLE, { id: USER_ID, rol: 'RECTOR' });

    expect(response.status).toBe(200);
    expect(response.body.errors).toEqual([
      { message: 'Solicitud no válida', extensions: { code: 'BAD_USER_INPUT' } },
    ]);
    expect(platform.auth.calls).toEqual([]);
  });

  it('R14 answers a broken JSON body without details', async () => {
    const response = await platform.broken(admin, '{"query": SECRETO');

    expect(response.status).toBe(400);
    expect(response.body).toEqual({ error: 'solicitud_invalida' });
    expect(platform.lines.join('\n')).not.toContain('SECRETO');
  });

  it('R15 keeps introspection disabled', async () => {
    const response = await platform.graphql(admin, '{ __schema { types { name } } }');

    expect(response.body.errors).toEqual([
      { message: 'Solicitud no válida', extensions: { code: 'BAD_USER_INPUT' } },
    ]);
    expect(response.body.data).toBeUndefined();
  });

  it('R4 rejects a request without a token before doing anything', async () => {
    const response = await platform.graphql(undefined, LIST);

    expect(response.status).toBe(401);
    expect(platform.auth.calls).toEqual([]);
  });
});
