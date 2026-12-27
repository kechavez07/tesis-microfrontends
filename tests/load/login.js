// (b) Full login with few iterations (issue #107). One virtual user per test user, so a TOTP code
// is never reused and lockouts are never shared. Usage: README.md.
import exec from 'k6/execution';

import {
  FACTOR, commonOptions, loadUsers, login, logout, modulesOf, queryModule, summaryOf,
} from './lib/bff.js';

const users = loadUsers();
const VUS = Number(__ENV.VUS || 1);
const ITERATIONS = Number(__ENV.ITERATIONS || 3);
if (VUS > users.length) throw new Error('VUS cannot exceed the number of test users');

// Below the five failures that lock an account (AUT-012, AUT-013, BIO-009).
const MAX_CONSECUTIVE_FAILURES = 3;
let failures = 0;

export const options = {
  ...commonOptions,
  scenarios: {
    login: { executor: 'per-vu-iterations', vus: VUS, iterations: ITERATIONS, maxDuration: '30m' },
  },
};

export default function () {
  const session = login(users[exec.vu.idInTest - 1]);
  if (!session) {
    failures += 1;
    if (failures >= MAX_CONSECUTIVE_FAILURES) {
      exec.test.abort('three consecutive login failures: stopping before the account locks');
    }
    return;
  }
  failures = 0;
  modulesOf(session.rol).forEach((name) => queryModule(name, session));
  logout(session);
}

export const handleSummary = summaryOf('login', { factor: FACTOR, vus: VUS, iteraciones: ITERATIONS });
