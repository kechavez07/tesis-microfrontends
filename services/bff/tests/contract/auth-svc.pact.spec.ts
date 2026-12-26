import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { MatchersV3, PactV3 } from '@pact-foundation/pact';
import { AuthSvcClient } from '../../src/auth/auth-svc.client';

const { like, regex, uuid } = MatchersV3;
const USER = '11111111-1111-4111-8111-111111111111';
const SESSION = '33333333-3333-4333-8333-333333333333';
const REQUEST_ID = '44444444-4444-4444-8444-444444444444';
const REQUEST_ID_MATCHER = uuid(REQUEST_ID);
const BEARER = regex(/^Bearer [\w-]+\.[\w-]+\.[\w-]+$/, 'Bearer aaa.bbb.ccc');
const headers = {
  Authorization: BEARER,
  'X-Request-Id': REQUEST_ID_MATCHER,
  'Content-Type': 'application/json',
};
const context = { token: 'aaa.bbb.ccc', requestId: REQUEST_ID };

// The consumer contract of `contracts/openapi/auth-svc.yaml`. auth-svc only implements
// /password today, so /totp, /perfil and /sesiones/*/revocacion are proven here (issue #64).
const pact = new PactV3({
  consumer: 'bff',
  provider: 'auth-svc',
  // Generated pacts belong in contracts/pact/ (owned by `arquitecto`); see the PR notes.
  dir: process.env.PACT_DIR ?? mkdtempSync(join(tmpdir(), 'bff-pact-')),
});

describe('bff → auth-svc contract', () => {
  it('[AUT-001] POST /password: next factor and auth-svc references', async () => {
    pact
      .given('el usuario existe con contraseña válida y TOTP activado')
      .uponReceiving('una contraseña válida')
      .withRequest({
        method: 'POST',
        path: '/password',
        headers,
        body: {
          email: 'persona@universidad.example',
          password: 'clave-ficticia-123',
          ip: '203.0.113.9',
        },
      })
      .willRespondWith({
        status: 200,
        headers: { 'Content-Type': 'application/json' },
        body: { usuario_ref: uuid(USER), sesion_ref: uuid(SESSION), siguiente_factor: 'TOTP' },
      });

    await pact.executeTest(async (server) => {
      const result = await new AuthSvcClient(server.url).verifyPassword(context, {
        email: 'persona@universidad.example',
        password: 'clave-ficticia-123',
        ip: '203.0.113.9',
      });
      expect(result).toEqual({
        status: 'ok',
        usuarioRef: USER,
        sesionRef: SESSION,
        siguienteFactor: 'TOTP',
      });
    });
  });

  it('[AUT-004] POST /password: uniform 401 is a denial', async () => {
    pact
      .given('la contraseña es incorrecta')
      .uponReceiving('una contraseña incorrecta')
      .withRequest({
        method: 'POST',
        path: '/password',
        headers,
        body: { email: 'persona@universidad.example', password: 'otra', ip: '203.0.113.9' },
      })
      .willRespondWith({ status: 401, body: { error: like('credenciales_invalidas') } });

    await pact.executeTest(async (server) => {
      const result = await new AuthSvcClient(server.url).verifyPassword(context, {
        email: 'persona@universidad.example',
        password: 'otra',
        ip: '203.0.113.9',
      });
      expect(result).toEqual({ status: 'denied' });
    });
  });

  it('[AUT-007] POST /totp: a valid code returns the signed assertion', async () => {
    pact
      .given('la sesión está en PENDIENTE_TOTP y el código es válido')
      .uponReceiving('un código TOTP válido')
      .withRequest({
        method: 'POST',
        path: '/totp',
        headers,
        body: { sesion_ref: SESSION, codigo: '123456', ip: '203.0.113.9' },
      })
      .willRespondWith({
        status: 200,
        headers: { 'Content-Type': 'application/json' },
        body: { asercion: regex(/^[\w-]+\.[\w-]+\.[\w-]+$/, 'aaa.bbb.ccc') },
      });

    await pact.executeTest(async (server) => {
      const result = await new AuthSvcClient(server.url).verifyTotp(context, {
        sesionRef: SESSION,
        codigo: '123456',
        ip: '203.0.113.9',
      });
      expect(result).toEqual({ status: 'ok', asercion: 'aaa.bbb.ccc' });
    });
  });

  it.each([true, false])(
    '[AUT-007] POST /totp: a wrong code is a denial (presesion_terminada=%s)',
    async (terminated) => {
      pact
        .given(
          `el código es incorrecto y la presesión ${terminated ? 'llega a 5 fallos' : 'sigue viva'}`,
        )
        .uponReceiving(`un código TOTP incorrecto, presesión terminada ${terminated}`)
        .withRequest({
          method: 'POST',
          path: '/totp',
          headers,
          body: { sesion_ref: SESSION, codigo: '000000', ip: '203.0.113.9' },
        })
        .willRespondWith({
          status: 401,
          headers: { 'Content-Type': 'application/json' },
          body: { error: 'verificacion_no_superada', presesion_terminada: terminated },
        });

      await pact.executeTest(async (server) => {
        const result = await new AuthSvcClient(server.url).verifyTotp(context, {
          sesionRef: SESSION,
          codigo: '000000',
          ip: '203.0.113.9',
        });
        expect(result).toEqual({ status: 'denied', presesionTerminada: terminated });
      });
    },
  );

  it('[AUT-007] GET /perfil: name and enrolment flag of the signed-in user', async () => {
    pact
      .given('existe una sesión activa del usuario')
      .uponReceiving('la lectura del perfil')
      .withRequest({
        method: 'GET',
        path: '/perfil',
        headers: { Authorization: BEARER, 'X-Request-Id': REQUEST_ID_MATCHER },
      })
      .willRespondWith({
        status: 200,
        headers: { 'Content-Type': 'application/json' },
        body: {
          usuario_id: uuid(USER),
          nombre: like('Persona Ficticia'),
          enrolamiento_requerido: false,
        },
      });

    await pact.executeTest(async (server) => {
      const result = await new AuthSvcClient(server.url).profile(context);
      expect(result).toEqual({
        usuarioId: USER,
        nombre: 'Persona Ficticia',
        enrolamientoRequerido: false,
      });
    });
  });

  it('[SES-009] POST /sesiones/{ref}/revocacion: logout is recorded in auth-db by auth-svc', async () => {
    pact
      .given('existe una sesión activa del usuario')
      .uponReceiving('la revocación por logout')
      .withRequest({
        method: 'POST',
        path: `/sesiones/${SESSION}/revocacion`,
        headers,
        body: { motivo: 'LOGOUT' },
      })
      .willRespondWith({ status: 204 });

    await pact.executeTest(async (server) => {
      await expect(
        new AuthSvcClient(server.url).revokeSession(context, { sesionRef: SESSION }),
      ).resolves.toBeUndefined();
    });
  });
});
