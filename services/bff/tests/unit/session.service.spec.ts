import { createHash } from 'node:crypto';
import { expiredCookie, presessionCookie, sessionCookie } from '../../src/session/cookies';
import { SessionService } from '../../src/session/session.service';
import { identity, OTHER_USER_ID, presession, SESSION_REF, USER_ID } from '../support/identities';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';

const sha256 = (value: string) => createHash('sha256').update(value).digest('hex');
const MINUTE = 60_000;

describe('session cookies (R1)', () => {
  const attributes = (cookie: string) => cookie.split('; ').slice(1).sort();

  it('[SES-001] __Host-sid is HttpOnly, Secure, SameSite=Strict, Path=/ and has no Domain', () => {
    const cookie = sessionCookie('opaque-value');

    expect(cookie.startsWith('__Host-sid=opaque-value; ')).toBe(true);
    expect(attributes(cookie)).toEqual(['HttpOnly', 'Path=/', 'SameSite=Strict', 'Secure']);
  });

  it('[SES-001] __Host-presid has the same attributes and lasts 300 s', () => {
    const cookie = presessionCookie('opaque-value');

    expect(cookie.startsWith('__Host-presid=opaque-value; ')).toBe(true);
    expect(attributes(cookie)).toEqual([
      'HttpOnly',
      'Max-Age=300',
      'Path=/',
      'SameSite=Strict',
      'Secure',
    ]);
  });

  it('[SES-001] expiring a cookie keeps the attributes required by the __Host- prefix', () => {
    const cookie = expiredCookie('__Host-presid');

    expect(cookie.startsWith('__Host-presid=; ')).toBe(true);
    expect(attributes(cookie)).toEqual([
      'HttpOnly',
      'Max-Age=0',
      'Path=/',
      'SameSite=Strict',
      'Secure',
    ]);
  });
});

describe('session lifecycle', () => {
  let clock: number;
  let repository: InMemorySessionRepository;
  let service: SessionService;

  beforeEach(() => {
    clock = Date.parse('2026-12-08T12:00:00.000Z');
    repository = new InMemorySessionRepository(() => clock);
    service = new SessionService(repository, () => clock);
  });

  const activate = async () => {
    const presid = await service.createPresession(presession);
    const sid = await service.activate(presid, identity);
    return { presid, sid: sid as string };
  };

  it('R1 identifiers are random, opaque and stored only as SHA-256 hashes', async () => {
    const first = await service.createPresession(presession);
    const second = await service.createPresession(presession);

    expect(first).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(second).not.toBe(first);
    expect([...repository.presessions.keys()]).toEqual([sha256(first), sha256(second)]);
    expect(JSON.stringify([...repository.presessions])).not.toContain(first);
  });

  it('[SES-003] activating issues a new identifier and removes the presession', async () => {
    const { presid, sid } = await activate();

    expect(sid).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(sid).not.toBe(presid);
    expect(repository.presessions.size).toBe(0);
    expect([...repository.sessions.keys()]).toEqual([sha256(sid)]);
    expect(await service.peek(presid)).toBeNull();
    expect(await service.peek(sid)).toMatchObject({
      usuarioId: USER_ID,
      sesionRef: SESSION_REF,
      estado: 'ACTIVA',
    });
  });

  it('[SES-003] a presession activates only once', async () => {
    const { presid } = await activate();

    expect(await service.activate(presid, identity)).toBeNull();
    expect(repository.sessions.size).toBe(1);
  });

  it('[SES-003] a presession of another user cannot be activated', async () => {
    const presid = await service.createPresession(presession);

    const sid = await service.activate(presid, { ...identity, usuarioId: OTHER_USER_ID });

    expect(sid).toBeNull();
    expect(repository.sessions.size).toBe(0);
  });

  it('[SES-003] an expired or unknown presession cannot be activated', async () => {
    const presid = await service.createPresession(presession);
    clock += 5 * MINUTE + 1;

    expect(await service.activate(presid, identity)).toBeNull();
    expect(await service.activate('unknown', identity)).toBeNull();
    expect(repository.sessions.size).toBe(0);
  });

  it('bff-auth.yaml#CSRF every session has its own secret, different from the identifier', async () => {
    const a = await activate();
    const b = await activate();

    const first = (await service.peek(a.sid))?.csrfSecret as string;
    const second = (await service.peek(b.sid))?.csrfSecret as string;
    expect(first).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(first).not.toBe(second);
    expect(first).not.toBe(a.sid);
  });

  it('[SES-006] renews the 15 min inactivity window on touch, but not on peek', async () => {
    const { sid } = await activate();
    clock += 10 * MINUTE;
    const live = await service.touch(sid);
    expect(live?.expiraInactividadEn).toEqual(new Date(clock + 15 * MINUTE));

    clock += 14 * MINUTE;
    expect(await service.peek(sid)).not.toBeNull();
    clock += 2 * MINUTE;
    expect(await service.peek(sid)).toBeNull();
    expect(await service.touch(sid)).toBeNull();
  });

  it('[SES-007] never extends a session beyond its 8 h absolute limit', async () => {
    const { sid } = await activate();
    const absolute = clock + 8 * 60 * MINUTE;
    for (let elapsed = 0; elapsed < 47 * 10; elapsed += 10) {
      clock += 10 * MINUTE;
      await service.touch(sid);
    }

    const live = await service.touch(sid);
    expect(live?.expiraAbsolutaEn).toEqual(new Date(absolute));
    expect(live?.expiraInactividadEn).toEqual(new Date(absolute));
    clock = absolute;
    expect(await service.touch(sid)).toBeNull();
  });
});
