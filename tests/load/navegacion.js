// (a) Navigation of the three modules with a session that already exists (issue #107).
// Usage and metric definitions: README.md.
import { check, sleep } from 'k6';
import exec from 'k6/execution';

import {
  FACTOR, commonOptions, loadUsers, login, logout, modulesOf, openModule, propagation,
  queryModule, readSession, summaryOf,
} from './lib/bff.js';

const VUS = Number(__ENV.VUS || 1);
const DURATION = __ENV.DURATION || '1m';
const THINK_S = Number(__ENV.THINK_S || 1);

const users = loadUsers();

export const options = { ...commonOptions, vus: VUS, duration: DURATION, setupTimeout: '10m' };

// One login per test user; the virtual users share those sessions, so load is on navigation.
export function setup() {
  const covered = new Set(users.flatMap((user) => modulesOf(user.rol)));
  if (covered.size < 3) throw new Error('the users file must cover the three modules (add an ADMIN)');
  return users.map((user, i) => {
    const session = login(user);
    if (!session) exec.test.abort(`setup: login of user ${i + 1} did not reach an active session`);
    return session;
  });
}

export default function (sessions) {
  const session = sessions[(exec.vu.idInTest - 1) % sessions.length];
  const alive = check(readSession(session.cookie), { 'session is active': (r) => r.status === 200 });
  if (!alive) propagation.add(false);
  else {
    for (const name of modulesOf(session.rol)) {
      openModule(name, session);
      queryModule(name, session);
    }
  }
  sleep(THINK_S);
}

export function teardown(sessions) {
  sessions.forEach(logout);
}

export const handleSummary = summaryOf('navegacion', { factor: FACTOR, vus: VUS, duracion: DURATION });
