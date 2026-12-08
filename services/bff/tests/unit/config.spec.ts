import { generateKeyPairSync } from 'node:crypto';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { loadConfig } from '../../src/config';

// Ephemeral keys generated per run: no key material is committed (R12).
const ec = generateKeyPairSync('ec', {
  namedCurve: 'P-256',
  privateKeyEncoding: { type: 'pkcs8', format: 'pem' },
  publicKeyEncoding: { type: 'spki', format: 'pem' },
});
const rsa = generateKeyPairSync('rsa', {
  modulusLength: 2048,
  privateKeyEncoding: { type: 'pkcs8', format: 'pem' },
  publicKeyEncoding: { type: 'spki', format: 'pem' },
});

describe('configuration fails closed (R12)', () => {
  let dir: string;

  const file = (name: string, content: string): string => {
    const path = join(dir, name);
    writeFileSync(path, content);
    return path;
  };

  const validEnv = (): NodeJS.ProcessEnv => ({
    APP_ORIGIN: 'https://plataforma.example',
    JWT_SIGNING_KEY_FILE: file('jwt_signing_key', ec.privateKey),
    AUTH_ASSERTION_PUBLIC_KEY_FILE: file('auth_assertion_public_key', ec.publicKey),
    REDIS_PASSWORD_FILE: file('redis_password', 'fictitious-redis-password\n'),
    REDIS_HOST: 'session-store',
    REDIS_PORT: '6379',
  });

  beforeEach(() => {
    dir = mkdtempSync(join(tmpdir(), 'bff-config-'));
  });

  afterEach(() => {
    rmSync(dir, { recursive: true, force: true });
  });

  const secrets = ['JWT_SIGNING_KEY_FILE', 'AUTH_ASSERTION_PUBLIC_KEY_FILE', 'REDIS_PASSWORD_FILE'];
  const required = [...secrets, 'REDIS_HOST', 'REDIS_PORT', 'APP_ORIGIN'];

  it.each(['https://plataforma.example', 'https://localhost', 'https://localhost:8443'])(
    'R2 accepts APP_ORIGIN=%s as it is',
    (origin) => {
      expect(loadConfig({ ...validEnv(), APP_ORIGIN: origin }).appOrigin).toBe(origin);
    },
  );

  it.each([
    'http://plataforma.example',
    'plataforma.example',
    'https://plataforma.example/',
    'https://plataforma.example/sso',
    'https://plataforma.example?a=1',
    'https://plataforma.example#top',
    'https://user@plataforma.example',
    'https://Plataforma.example',
    'https://plataforma.example:443',
    'https://a.example,https://b.example',
    'null',
    '*',
  ])('R2 refuses to start with APP_ORIGIN=%s and names the variable', (origin) => {
    expect(() => loadConfig({ ...validEnv(), APP_ORIGIN: origin })).toThrow('APP_ORIGIN');
  });

  it('R12 loads both keys and the Redis settings, trimming the password', () => {
    const config = loadConfig(validEnv());

    expect(config.jwtSigningKey.type).toBe('private');
    expect(config.authAssertionPublicKey.type).toBe('public');
    expect(config.redis).toEqual({
      host: 'session-store',
      port: 6379,
      password: 'fictitious-redis-password',
    });
  });

  it.each(required)('R12 refuses to start without %s and names it', (name) => {
    const env = validEnv();
    delete env[name];

    expect(() => loadConfig(env)).toThrow(name);
  });

  it.each(secrets)('R12 refuses to start when the file of %s does not exist', (name) => {
    const env = { ...validEnv(), [name]: join(dir, 'missing') };

    expect(() => loadConfig(env)).toThrow(name);
  });

  it.each(secrets)('R12 refuses to start when the file of %s is empty', (name) => {
    const env = { ...validEnv(), [name]: file('empty', ' \n') };

    expect(() => loadConfig(env)).toThrow(name);
  });

  it.each([
    ['JWT_SIGNING_KEY_FILE', 'not a PEM'],
    ['JWT_SIGNING_KEY_FILE', rsa.privateKey],
    ['JWT_SIGNING_KEY_FILE', ec.publicKey],
    ['AUTH_ASSERTION_PUBLIC_KEY_FILE', 'not a PEM'],
    ['AUTH_ASSERTION_PUBLIC_KEY_FILE', rsa.publicKey],
    ['AUTH_ASSERTION_PUBLIC_KEY_FILE', ec.privateKey],
  ])('R12 rejects a key in %s that is not the expected P-256 PEM (case %#)', (name, content) => {
    const env = { ...validEnv(), [name]: file('bad_key', content) };

    let message = '';
    try {
      loadConfig(env);
    } catch (error) {
      message = (error as Error).message;
    }

    expect(message).toContain(name);
    // R11: the error names the variable, never the value.
    expect(message).not.toContain(content);
  });

  it.each(['0', 'abc', '70000'])('R12 rejects REDIS_PORT=%s', (port) => {
    expect(() => loadConfig({ ...validEnv(), REDIS_PORT: port })).toThrow('REDIS_PORT');
  });
});
