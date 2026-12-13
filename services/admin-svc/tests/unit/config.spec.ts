import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { loadConfig, loadDbConfig } from '../../src/config';

describe('configuration fails closed (R12)', () => {
  let dir: string;

  const file = (name: string, content: string): string => {
    const path = join(dir, name);
    writeFileSync(path, content);
    return path;
  };

  const validEnv = (): NodeJS.ProcessEnv => ({
    DB_HOST: 'admin-db',
    DB_PORT: '5432',
    DB_NAME: 'admin',
    DB_USER: 'admin',
    DB_PASSWORD_FILE: file('admin_db_password', 'fictitious-db-password\n'),
    BFF_URL: 'http://bff:3000',
    AUTH_SVC_URL: 'http://auth-svc:8000',
  });

  const messageOf = (env: NodeJS.ProcessEnv): string => {
    try {
      loadConfig(env);
    } catch (error) {
      return (error as Error).message;
    }
    return '';
  };

  beforeEach(() => {
    dir = mkdtempSync(join(tmpdir(), 'admin-config-'));
  });

  afterEach(() => {
    rmSync(dir, { recursive: true, force: true });
  });

  it('R12 loads the URLs of the bff and auth-svc', () => {
    expect(loadConfig(validEnv())).toMatchObject({
      bffUrl: 'http://bff:3000',
      authSvcUrl: 'http://auth-svc:8000',
    });
  });

  it.each(['BFF_URL', 'AUTH_SVC_URL'])('R12 refuses to start without %s', (name) => {
    const env = validEnv();
    delete env[name];

    expect(() => loadConfig(env)).toThrow(name);
  });

  it('R13 lets admin-migrate load the database settings without the service URLs', () => {
    const env = validEnv();
    delete env.BFF_URL;
    delete env.AUTH_SVC_URL;

    expect(loadDbConfig(env).host).toBe('admin-db');
  });

  it('R12 loads the database settings, reading and trimming the password file', () => {
    expect(loadConfig(validEnv()).db).toEqual({
      host: 'admin-db',
      port: 5432,
      database: 'admin',
      user: 'admin',
      password: 'fictitious-db-password',
    });
  });

  it.each(['DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD_FILE'])(
    'R12 refuses to start without %s and names it',
    (name) => {
      const env = validEnv();
      delete env[name];

      expect(() => loadConfig(env)).toThrow(name);
    },
  );

  it.each(['DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD_FILE'])(
    'R12 refuses to start with a blank %s',
    (name) => {
      expect(() => loadConfig({ ...validEnv(), [name]: '  ' })).toThrow(name);
    },
  );

  it('R12 refuses to start when the password file does not exist', () => {
    const env = { ...validEnv(), DB_PASSWORD_FILE: join(dir, 'missing') };

    expect(() => loadConfig(env)).toThrow('DB_PASSWORD_FILE');
  });

  it('R12 refuses to start when the password file is empty', () => {
    const env = { ...validEnv(), DB_PASSWORD_FILE: file('empty', ' \n') };

    expect(() => loadConfig(env)).toThrow('DB_PASSWORD_FILE');
  });

  it.each(['0', 'abc', '70000', '54.32'])(
    'R11 rejects DB_PORT=%s naming the variable and not the value',
    (port) => {
      const message = messageOf({ ...validEnv(), DB_PORT: port });

      expect(message).toBe('DB_PORT must be a port number');
    },
  );

  it.each([undefined, 'production', 'development'])(
    'R12 ignores a plain DB_PASSWORD when NODE_ENV is %s',
    (nodeEnv) => {
      const env: NodeJS.ProcessEnv = {
        ...validEnv(),
        NODE_ENV: nodeEnv,
        DB_PASSWORD: 'plain-password',
      };
      delete env.DB_PASSWORD_FILE;

      const message = messageOf(env);

      expect(message).toContain('DB_PASSWORD_FILE');
      expect(message).not.toContain('plain-password');
    },
  );

  it('R12 accepts DB_PASSWORD only in the CI test container', () => {
    const env: NodeJS.ProcessEnv = { ...validEnv(), NODE_ENV: 'test', DB_PASSWORD: 'ci-password' };
    delete env.DB_PASSWORD_FILE;

    expect(loadConfig(env).db.password).toBe('ci-password');
  });

  it('R12 prefers DB_PASSWORD_FILE over DB_PASSWORD, even in the test container', () => {
    const env = { ...validEnv(), NODE_ENV: 'test', DB_PASSWORD: 'ci-password' };

    expect(loadConfig(env).db.password).toBe('fictitious-db-password');
  });
});
