import { createHash } from 'node:crypto';
import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';
import { SessionService, type Identity } from '../../src/session/session.service';
import { InternalTokenIssuer } from '../../src/tokens/internal-token.issuer';
import { FakeAuthSvc } from '../support/fake-auth-svc';
import { identity, presession, USER_ID } from '../support/identities';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';
import { InMemoryReplayStore, newKeyPair, readInternalToken } from '../support/tokens';

const ORIGIN = 'https://plataforma.example';
const NOW = Date.parse('2026-12-10T12:00:00.000Z');
const REQ_ID = '55555555-5555-4555-8555-555555555555';

const MODULES = ['admin', 'academico', 'biblioteca'] as const;
type Module = (typeof MODULES)[number];

/** One operation that is valid against each module's SDL. */
const VALID: Record<Module, string> = {
  admin: '{ usuarios { total } }',
  academico: '{ misCalificaciones { nota materia { nombre } } }',
  biblioteca: '{ libros { total elementos { titulo } } }',
};

const REJECTED = {
  errors: [{ message: 'Solicitud no válida', extensions: { code: 'BAD_USER_INPUT' } }],
};

describe('GraphQL router per module', () => {
  const internal = newKeyPair();
  // The fake is a generic recording HTTP server: one per domain service.
  const services: Record<Module, FakeAuthSvc> = {
    admin: new FakeAuthSvc(),
    academico: new FakeAuthSvc(),
    biblioteca: new FakeAuthSvc(),
  };
  let app: NestExpressApplication;
  let repository: InMemorySessionRepository;
  let sessions: SessionService;
  let lines: string[];

  const start = async (introspection = false): Promise<void> => {
    app = await createApp({
      redis: { ping: async () => 'PONG' },
      sessions: repository,
      now: () => NOW,
      appOrigin: ORIGIN,
      writeLog: (line) => lines.push(line),
      login: {
        authSvcUrl: 'http://auth-svc.invalid',
        internalSigningKey: internal.privateKey,
        assertionPublicKey: newKeyPair().publicKey,
        assertionReplay: new InMemoryReplayStore(),
        trustedProxies: [],
      },
      graphql: {
        services: {
          admin: services.admin.url,
          academico: services.academico.url,
          biblioteca: services.biblioteca.url,
        },
        introspection,
      },
    });
  };

  beforeAll(() => Promise.all(MODULES.map((m) => services[m].start())));
  afterAll(() => Promise.all(MODULES.map((m) => services[m].stop())));
  beforeEach(async () => {
    lines = [];
    for (const m of MODULES) {
      services[m].requests.length = 0;
      services[m].on('POST /graphql', { status: 200, body: { data: { from: m } } });
    }
    repository = new InMemorySessionRepository(() => NOW);
    sessions = new SessionService(repository, () => NOW);
    await start();
  });
  afterEach(() => app.close());

  const signIn = async (over: Partial<Identity> = {}) => {
    const presid = await sessions.createPresession(presession);
    const sid = (await sessions.activate(presid, { ...identity, ...over })) ?? 'no-session-id';
    const csrf = (await sessions.peek(sid))?.csrfSecret ?? 'no-session';
    return { sid, headers: { Cookie: `__Host-sid=${sid}`, 'X-CSRF-Token': csrf } };
  };

  const post = (module: string, body: unknown, headers: Record<string, string>) =>
    request(app.getHttpServer())
      .post(`/graphql/${module}`)
      .set({ Origin: ORIGIN, 'Content-Type': 'application/json', ...headers })
      .send(JSON.stringify(body));

  const received = () => MODULES.flatMap((m) => services[m].requests);
  const claimsOf = async (call: { headers: { authorization?: string } }) =>
    (
      await readInternalToken(
        String(call.headers.authorization).replace('Bearer ', ''),
        internal.publicKey,
      )
    ).payload;

  describe('forwarding', () => {
    it.each(MODULES)('R6 forwards a valid %s operation and returns its answer', async (m) => {
      const { headers } = await signIn();

      const response = await post(m, { query: VALID[m] }, headers);

      expect(response.status).toBe(200);
      expect(response.body).toEqual({ data: { from: m } });
      expect(response.headers['cache-control']).toBe('no-store');
      expect(received()).toHaveLength(1);
      expect(services[m].calls('POST /graphql')).toHaveLength(1);
    });

    it('[TOK-001] [TOK-002] each call gets its own token with the audience of its service', async () => {
      const { headers } = await signIn();

      await post('biblioteca', { query: VALID.biblioteca }, headers);
      await post('academico', { query: VALID.academico }, headers);
      await post('academico', { query: VALID.academico }, headers);
      await post('admin', { query: VALID.admin }, headers);

      const [library] = await Promise.all(services.biblioteca.requests.map(claimsOf));
      const [first, second] = await Promise.all(services.academico.requests.map(claimsOf));
      const [admin] = await Promise.all(services.admin.requests.map(claimsOf));
      expect(library.aud).toBe('biblioteca-svc');
      expect(first.aud).toBe('academico-svc');
      expect(second.aud).toBe('academico-svc');
      expect(admin.aud).toBe('admin-svc');
      expect(new Set([library.jti, first.jti, second.jti, admin.jti]).size).toBe(4);
      for (const claims of [library, first, second, admin]) {
        expect(claims.sub).toBe(USER_ID);
        expect(claims.roles).toEqual(['ESTUDIANTE']);
        expect(claims.amr).toEqual(['pwd', 'otp']);
        expect(Number(claims.exp) - Number(claims.iat)).toBeLessThanOrEqual(300);
      }
    });

    it('ADR-0020 only the admin-svc token carries sid, as a hash of the identifier', async () => {
      const { sid, headers } = await signIn({ roles: ['ADMIN'] });

      await post('admin', { query: VALID.admin }, headers);
      await post('academico', { query: VALID.academico }, headers);

      const admin = await claimsOf(services.admin.requests[0]);
      expect(admin.sid).toBe(createHash('sha256').update(sid).digest('hex'));
      expect(await claimsOf(services.academico.requests[0])).not.toHaveProperty('sid');
    });

    it('[TOK-015] forwards only the allowed headers and body fields', async () => {
      const { headers } = await signIn();

      await post(
        'academico',
        {
          query: 'query Notas($n: Int) { estudiantesDeMiSemestre(limite: $n) { total } }',
          variables: { n: 5 },
          operationName: 'Notas',
          extensions: { injected: true },
          usuarioId: 'someone-else',
        },
        {
          ...headers,
          Authorization: 'Bearer browser-token',
          'X-User-Id': '22222222-2222-4222-8222-222222222222',
          'X-Forwarded-For': '10.0.0.1',
          'X-Request-Id': REQ_ID,
        },
      );

      const [call] = services.academico.requests;
      const transport = ['host', 'connection', 'content-length'];
      expect(
        Object.keys(call.headers)
          .filter((name) => !transport.includes(name))
          .sort(),
      ).toEqual(['authorization', 'content-type', 'x-request-id']);
      expect(call.headers['x-request-id']).toBe(REQ_ID);
      expect(call.headers.authorization).not.toContain('browser-token');
      expect((await claimsOf(call)).aud).toBe('academico-svc');
      expect(call.body).toEqual({
        query: 'query Notas($n: Int) { estudiantesDeMiSemestre(limite: $n) { total } }',
        variables: { n: 5 },
        operationName: 'Notas',
      });
    });
  });

  describe('session, CSRF and state', () => {
    it.each(['TOTP', 'FACE', 'CAMBIO_PASSWORD', 'CONFIGURAR_TOTP'] as const)(
      '[TOK-017] [AUT-002] a presession waiting for %s reaches no domain service',
      async (siguienteFactor) => {
        const presid = await sessions.createPresession({ ...presession, siguienteFactor });

        for (const m of MODULES) {
          for (const name of ['__Host-presid', '__Host-sid']) {
            const response = await post(m, { query: VALID[m] }, { Cookie: `${name}=${presid}` });

            expect(response.status).toBe(401);
          }
        }
        expect(received()).toHaveLength(0);
      },
    );

    it.each(MODULES)(
      '[TOK-017] a session pending enrolment gets 403 on %s and no token',
      async (m) => {
        const { headers } = await signIn();
        for (const entry of repository.sessions.values()) {
          Object.assign(entry.value, { estado: 'PENDIENTE_ENROLAMIENTO' });
        }

        const response = await post(m, { query: VALID[m] }, headers);

        expect(response.status).toBe(403);
        expect(response.body).toEqual({ error: 'prohibido' });
        expect(received()).toHaveLength(0);
      },
    );

    it('[SES-004] rejects a missing or wrong CSRF token and a foreign Origin', async () => {
      const { headers } = await signIn();
      const body = { query: VALID.academico };

      for (const bad of [
        { Cookie: headers.Cookie },
        { ...headers, 'X-CSRF-Token': 'wrong' },
        { ...headers, Origin: 'https://evil.example' },
      ]) {
        expect((await post('academico', body, bad)).status).toBe(403);
      }
      expect(received()).toHaveLength(0);
    });
  });

  describe('unknown module', () => {
    it.each(['inexistente', 'constructor', '__proto__', 'ADMIN', 'academico-svc'])(
      '[TOK-012] answers a generic 404 for %s and calls nothing',
      async (name) => {
        const { headers } = await signIn();

        const response = await post(name, { query: VALID.academico }, headers);

        expect(response.status).toBe(404);
        expect(response.body).toEqual({ error: 'no_encontrado' });
        expect(received()).toHaveLength(0);
      },
    );
  });

  describe('validation against the module SDL', () => {
    const expectRejected = async (module: Module, body: unknown) => {
      const { headers } = await signIn();

      const response = await post(module, body, headers);

      expect(response.status).toBe(200);
      expect(response.body).toEqual(REJECTED);
      expect(received()).toHaveLength(0);
    };

    it('[TOK-013] a field of another module does not reach the service', async () => {
      await expectRejected('biblioteca', { query: VALID.academico });
    });

    it.each([
      ['a misspelt field, without suggestions', '{ libros { totl } }'],
      ['a syntax error', '{ libros {'],
      ['an unknown argument', '{ libros(usuarioId: "x") { total } }'],
      ['a missing required argument', 'mutation { reservar { id } }'],
      ['a subscription', 'subscription { libros { total } }'],
      ['a type definition', 'type Query { x: Int }'],
    ])('[TOK-013] rejects %s', async (_label, query) => {
      await expectRejected('biblioteca', { query });
    });

    it('[TOK-013] rejects an operationName that selects no operation', async () => {
      await expectRejected('biblioteca', { query: VALID.biblioteca, operationName: 'Otra' });
      await expectRejected('biblioteca', {
        query: 'query A { libros { total } } query B { libros { total } }',
      });
    });

    it.each([
      ['no query', {}],
      ['a query that is not text', { query: 1 }],
      ['a batch', [{ query: VALID.biblioteca }]],
      ['variables that are not an object', { query: VALID.biblioteca, variables: [1] }],
      ['an operationName that is not text', { query: VALID.biblioteca, operationName: 1 }],
    ])('R14 answers 400 to a body with %s', async (_label, body) => {
      const { headers } = await signIn();

      const response = await post('biblioteca', body, headers);

      expect(response.status).toBe(400);
      expect(response.body).toEqual({ error: 'solicitud_invalida' });
      expect(received()).toHaveLength(0);
    });
  });

  describe('limits', () => {
    it('R6 R14 a JSON body over the parser limit is a generic 413, not a 500', async () => {
      const { headers } = await signIn();
      const oversized = { query: VALID.admin, variables: { relleno: 'x'.repeat(200_000) } };

      const response = await post('admin', oversized, headers);

      expect(response.status).toBe(413);
      expect(response.body).toEqual({ error: 'carga_demasiado_grande' });
      expect(received()).toEqual([]);
    });

    // Each alias selects two fields: `libros` and `total`.
    const aliases = (count: number) =>
      Array.from({ length: count }, (_, i) => `a${i}: libros { total }`).join(' ');

    // The contracts have no type deep enough to reach the limit, so these use introspection,
    // enabled as with GRAPHQL_INTROSPECTION=true. `__type`, each `ofType` and `name` are one level.
    const nested = (depth: number) =>
      `{ __type(name: "Query") { ${'ofType { '.repeat(depth - 2)}name${' }'.repeat(depth - 2)} } }`;

    // Two fields whatever its size: only the token count grows. 12 tokens plus one per id.
    const withTokens = (count: number) =>
      `{ asignaciones(usuarioIds: [${'"a" '.repeat(count - 12)}]) { nombre } }`;

    const expectForwarded = async (module: Module, query: string) => {
      const { headers } = await signIn();

      const response = await post(module, { query }, headers);

      expect(response.body).toEqual({ data: { from: module } });
      expect(received()).toHaveLength(1);
    };

    const expectLimited = async (module: Module, query: string) => {
      const { headers } = await signIn();

      const response = await post(module, { query }, headers);

      expect(response.body).toEqual(REJECTED);
      expect(received()).toHaveLength(0);
    };

    describe('depth', () => {
      beforeEach(async () => {
        await app.close();
        await start(true);
      });

      it('R6 accepts a query exactly 8 levels deep', async () => {
        await expectForwarded('biblioteca', nested(8));
      });

      it('R6 rejects a query 9 levels deep', async () => {
        await expectLimited('biblioteca', nested(9));
      });

      it('R6 counts the depth reached through a fragment', async () => {
        await expectLimited(
          'biblioteca',
          `{ __type(name: "Query") { ...F } } fragment F on __Type { ${'ofType { '.repeat(7)}name${' }'.repeat(7)} }`,
        );
      });
    });

    it('R6 accepts a query with exactly 100 fields', async () => {
      await expectForwarded('biblioteca', `{ ${aliases(50)} }`);
    });

    it('R6 rejects a query with 101 fields', async () => {
      await expectLimited('biblioteca', `{ ${aliases(50)} __typename }`);
    });

    it('R6 accepts a document with exactly 2000 tokens', async () => {
      await expectForwarded('academico', withTokens(2000));
    });

    it('R6 rejects a document with 2001 tokens, even with only two fields', async () => {
      await expectLimited('academico', withTokens(2001));
    });

    it('R6 accepts the deepest query the contracts allow', async () => {
      const { headers } = await signIn();

      const response = await post(
        'academico',
        {
          query: '{ estudiantesDeMiSemestre { elementos { calificaciones { materia { id } } } } }',
        },
        headers,
      );

      expect(response.body).toEqual({ data: { from: 'academico' } });
    });

    it('R6 counts the fields repeated through fragments', async () => {
      await expectLimited(
        'biblioteca',
        `{ ${'...F '.repeat(51)} } fragment F on Query { libros { total } }`,
      );
    });
  });

  describe('[BIO-008] long strings never reach a domain service', () => {
    const TOO_LARGE = { error: 'carga_demasiado_grande' };
    // Synthetic base64 text, never a real image (R8).
    const text = (length: number) => 'QUJD'.repeat(Math.ceil(length / 4)).slice(0, length);
    const search = 'query($q: String) { libros(busqueda: $q) { total } }';
    const literal = (value: string) => `{ libros(busqueda: "${value}") { total } }`;
    const block = (value: string) => `{ libros(busqueda: """${value}""") { total } }`;

    let issue: jest.SpyInstance;
    beforeEach(() => {
      issue = jest.spyOn(InternalTokenIssuer.prototype, 'issue');
    });
    afterEach(() => issue.mockRestore());

    const expectTooLarge = async (module: Module, body: unknown) => {
      const { headers } = await signIn({ roles: ['ADMIN'] });

      const response = await post(module, body, headers);

      expect(response.status).toBe(413);
      expect(response.body).toEqual(TOO_LARGE);
      expect(issue).not.toHaveBeenCalled();
      expect(received()).toHaveLength(0);
    };

    const expectForwarded = async (body: unknown) => {
      const { headers } = await signIn();

      const response = await post('biblioteca', body, headers);

      expect(response.body).toEqual({ data: { from: 'biblioteca' } });
      expect(received()).toHaveLength(1);
    };

    it.each<[string, Module, unknown]>([
      ['a variable', 'biblioteca', { query: search, variables: { q: text(1001) } }],
      [
        'an image-sized variable under the parser limit',
        'biblioteca',
        { query: search, variables: { q: text(64_000) } },
      ],
      [
        'a variable nested in objects and lists',
        'admin',
        {
          query: VALID.admin,
          variables: { a: [{ b: ['ok', { c: text(1001) }] }] },
        },
      ],
      ['an object key', 'admin', { query: VALID.admin, variables: { a: [{ [text(1001)]: 1 }] } }],
      ['a literal', 'biblioteca', { query: literal(text(1001)) }],
      ['a block literal', 'biblioteca', { query: block(text(1001)) }],
      [
        'a literal inside a list',
        'academico',
        { query: `{ asignaciones(usuarioIds: ["a", "${text(1001)}"]) { nombre } }` },
      ],
      [
        'the default value of a variable',
        'biblioteca',
        { query: `query($q: String = "${text(1001)}") { libros(busqueda: $q) { total } }` },
      ],
    ])('rejects 1001 characters or more in %s with 413', async (_, module, body) => {
      await expectTooLarge(module, body);
    });

    it('rejects a long string nested too deep for a recursive walk', async () => {
      const { headers } = await signIn();
      const depth = 20_000;
      const nested = `${'['.repeat(depth)}"${text(1001)}"${']'.repeat(depth)}`;

      const response = await request(app.getHttpServer())
        .post('/graphql/biblioteca')
        .set({ Origin: ORIGIN, 'Content-Type': 'application/json', ...headers })
        .send(`{"query":${JSON.stringify(search)},"variables":{"q":${nested}}}`);

      expect(response.status).toBe(413);
      expect(response.body).toEqual(TOO_LARGE);
      expect(issue).not.toHaveBeenCalled();
      expect(received()).toHaveLength(0);
    });

    it.each<[string, unknown]>([
      ['a variable', { query: search, variables: { q: text(1000) } }],
      ['an object key', { query: search, variables: { [text(1000)]: null } }],
      ['a literal', { query: literal(text(1000)) }],
      ['a block literal', { query: block(text(1000)) }],
      // Characters, not UTF-16 units: each of these takes two.
      ['a variable outside the basic plane', { query: search, variables: { q: '𝔸'.repeat(1000) } }],
    ])('forwards exactly 1000 characters in %s', async (_, body) => {
      await expectForwarded(body);
    });

    // Padded with a comment, which is forwarded as is.
    const queryOf = (length: number) => {
      const query = `${VALID.biblioteca} #`;
      return query + 'A'.repeat(length - query.length);
    };
    const named = (name: string) => ({
      query: `query ${name} { libros { total } }`,
      operationName: name,
    });

    it.each<[string, unknown]>([
      ['a query of 10 001 characters', { query: queryOf(10_001) }],
      ['an operationName of 1001 characters', named('a'.repeat(1001))],
    ])('rejects %s with 413', async (_, body) => {
      await expectTooLarge('biblioteca', body);
    });

    it.each<[string, unknown]>([
      ['a query of exactly 10 000 characters', { query: queryOf(10_000) }],
      ['an operationName of exactly 1000 characters', named('a'.repeat(1000))],
    ])('forwards %s', async (_, body) => {
      await expectForwarded(body);
    });

    it('R11 logs the event without the value', async () => {
      const value = text(1001);

      await expectTooLarge('biblioteca', { query: search, variables: { q: value } });

      const events = lines.map((line) => JSON.parse(line) as Record<string, unknown>);
      expect(events).toContainEqual(
        expect.objectContaining({
          level: 'warn',
          event: 'graphql_string_too_long',
          module: 'biblioteca',
        }),
      );
      expect(lines.join('\n')).not.toContain(value.slice(0, 16));
    });
  });

  describe('introspection', () => {
    const queries = [
      '{ __schema { types { name } } }',
      '{ __type(name: "Query") { name } }',
      'query { ...F } fragment F on Query { __schema { queryType { name } } }',
    ];

    it.each(MODULES)('[TOK-014] is rejected on %s in production', async (m) => {
      const { headers } = await signIn();

      for (const query of queries) {
        expect((await post(m, { query }, headers)).body).toEqual(REJECTED);
      }
      expect(received()).toHaveLength(0);
    });

    it('[TOK-014] still allows __typename, which Apollo adds to every query', async () => {
      const { headers } = await signIn();

      const response = await post('biblioteca', { query: '{ libros { __typename } }' }, headers);

      expect(response.body).toEqual({ data: { from: 'biblioteca' } });
    });

    it('is forwarded when introspection is enabled for development', async () => {
      await app.close();
      await start(true);
      const { headers } = await signIn();

      const response = await post('admin', { query: queries[1] }, headers);

      expect(response.body).toEqual({ data: { from: 'admin' } });
    });
  });

  describe('failures of the domain service', () => {
    it('[TOK-011] a 401 answers a generic 502, is audited and is not retried', async () => {
      services.academico.on('POST /graphql', { status: 401, body: { detail: 'aud mismatch' } });
      const { headers } = await signIn();

      const response = await post('academico', { query: VALID.academico }, headers);

      expect(response.status).toBe(502);
      expect(response.body).toEqual({ error: 'error_interno' });
      expect(received()).toHaveLength(1);
      expect(lines.join('\n')).toContain('internal_token_rejected');
      expect(lines.join('\n')).not.toContain('aud mismatch');
    });

    it.each([
      ['a 500', { status: 500, body: { trace: 'secret' } }],
      ['a body that is not a GraphQL response', { status: 200, body: ['secret'] }],
      ['an empty body', { status: 200 }],
    ])('R14 answers a generic 502 to %s', async (_label, reply) => {
      services.biblioteca.on('POST /graphql', reply);
      const { headers } = await signIn();

      const response = await post('biblioteca', { query: VALID.biblioteca }, headers);

      expect(response.status).toBe(502);
      expect(response.body).toEqual({ error: 'error_interno' });
    });

    it('R11 never logs the query, the variables or the token', async () => {
      const { sid, headers } = await signIn();

      await post(
        'biblioteca',
        { query: '{ libros(busqueda: "texto-privado") { total } }' },
        headers,
      );

      const log = lines.join('\n');
      expect(log).not.toContain('texto-privado');
      expect(log).not.toContain(sid);
      expect(log).not.toContain('eyJ');
    });
  });
});
