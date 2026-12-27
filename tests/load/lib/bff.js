// The browser's view of the platform: same origin, opaque cookies, CSRF header (R1, R2). Nothing
// here logs a body, a cookie or a code (R11).
import http from 'k6/http';
import crypto from 'k6/crypto';
import { sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

import { base32Decode, stepAt, totpCode, STEP_S } from './totp.js';
import { framesFor, multipart } from './multipart.js';
import { localOrigin, outsideRepo } from './target.js';
import { report, TREND_STATS } from './summary.js';

export const ORIGIN = localOrigin(__ENV.BASE_URL);
const OUT_DIR = __ENV.OUT_DIR || '../../docs/evidencias/rendimiento';
export const FACTOR = __ENV.FACTOR || 'totp';
if (FACTOR !== 'totp' && FACTOR !== 'face') throw new Error('FACTOR must be totp or face');

export const commonOptions = {
  // The local edge-proxy uses Caddy's internal CA; localOrigin() keeps this on the loopback.
  insecureSkipTLSVerify: true,
  summaryTrendStats: TREND_STATS,
};

const MODULES = ['academico', 'biblioteca', 'admin'];
const PROBES = {
  academico: {
    ESTUDIANTE: '{ miSemestre { semestre materias { codigo nombre } } misCalificaciones { nota } }',
    DOCENTE: '{ miSemestre { semestre } estudiantesDeMiSemestre { total elementos { nombre } } }',
  },
  biblioteca: {
    ESTUDIANTE: '{ libros { total elementos { codigo disponibles } } misReservas { id } }',
    DOCENTE: '{ libros { total elementos { codigo disponibles } } misReservas { id } }',
  },
  admin: { ADMIN: '{ usuarios { total elementos { id rol } } }' },
};

export const loginOk = new Rate('login_exito');
export const propagation = new Rate('sesion_propagada');
const loginTime = new Trend('login_duracion', true);
const facePipeline = new Trend('pipeline_facial', true);
const pageTime = new Trend('respuesta_pagina', true);
const responseTime = {};
const latency = {};
for (const name of MODULES) {
  responseTime[name] = new Trend(`respuesta_${name}`, true); // whole request
  latency[name] = new Trend(`latencia_${name}`, true); // time to first byte
}

const REPO_ROOT = import.meta.resolve('../../../').replace('file://', '');
const read = (path, mode) => open(outsideRepo(path, REPO_ROOT), mode);

/**
 * The users file only holds paths to the secrets (R12). Face frames are the ones the person
 * supplies outside the repository (issue #107); they are read into memory and never written (R8).
 */
export function loadUsers() {
  return JSON.parse(read(__ENV.USERS_FILE)).usuarios.map((user) => {
    const rostro = {};
    if (FACTOR === 'face') {
      for (const [gesture, paths] of Object.entries(user.rostro || {})) {
        rostro[gesture] = paths.map((path) => read(path, 'b'));
      }
    }
    return {
      email: user.email,
      rol: user.rol,
      password: read(user.passwordFile).trim(),
      totpKey: base32Decode(read(user.totpSecretFile)),
      rostro,
    };
  });
}

const headers = (extra) => ({ headers: { Origin: ORIGIN, ...extra }, redirects: 0 });
const json = (extra) => headers({ 'Content-Type': 'application/json', ...extra });
const post = (path, body, params) => http.post(`${ORIGIN}${path}`, body, params);
const cookieOf = (res, name) => res.cookies[name]?.[0]?.value;

// A code is accepted once (AUT-008): use only a step later than the last one used here. Starting
// at the current step also covers a run that has just ended.
const lastStep = {};
function nextCode(user) {
  lastStep[user.email] ??= stepAt(Date.now());
  while (stepAt(Date.now()) <= lastStep[user.email]) {
    sleep(STEP_S - ((Date.now() / 1000) % STEP_S) + 0.1);
  }
  const step = stepAt(Date.now());
  lastStep[user.email] = step;
  return totpCode(user.totpKey, step, (key, data) => crypto.hmac('sha1', key, data, 'hex'));
}

function secondFactor(user) {
  if (FACTOR === 'totp') {
    const code = nextCode(user); // may wait; the wait is not part of any measured time
    return [post('/bff/auth/totp', JSON.stringify({ codigo: code }), json())];
  }
  const challenge = post('/bff/auth/face/challenge', null, headers());
  if (challenge.status !== 201) return [challenge];
  const { challenge_id, nonce, instruccion } = challenge.json();
  const { body, contentType } = multipart({ challenge_id, nonce }, framesFor(instruccion, user.rostro));
  const verify = post('/bff/auth/face/verify', body, headers({ 'Content-Type': contentType }));
  facePipeline.add(verify.timings.duration);
  return [challenge, verify];
}

/** Full two-factor login. Returns the session, or null when any step fails. */
export function login(user) {
  http.cookieJar().clear(ORIGIN);
  const first = post('/bff/auth/password',
    JSON.stringify({ email: user.email, password: user.password }), json());
  const steps = [first, ...(first.status === 200 ? secondFactor(user) : [])];
  const last = steps[steps.length - 1];
  const cookie = last.status === 204 ? cookieOf(last, '__Host-sid') : undefined;

  let session = null;
  if (cookie) {
    const current = readSession(cookie);
    steps.push(current);
    // PENDIENTE_ENROLAMIENTO reaches no module (SES-015): the test user is not ready.
    if (current.status === 200 && current.json('estado') === 'ACTIVA') {
      session = { cookie, csrf: current.json('csrfToken'), rol: user.rol };
    }
  }
  loginOk.add(session !== null);
  if (session) loginTime.add(steps.reduce((total, res) => total + res.timings.duration, 0));
  return session;
}

const withSession = (cookie, extra) => headers({ Cookie: `__Host-sid=${cookie}`, ...extra });
export const readSession = (cookie) => http.get(`${ORIGIN}/bff/session`, withSession(cookie));

export const modulesOf = (rol) => MODULES.filter((name) => PROBES[name][rol]);

/** One data request per module with the same cookie: that is the session propagating. */
export function queryModule(name, session) {
  const res = http.post(`${ORIGIN}/graphql/${name}`, JSON.stringify({ query: PROBES[name][session.rol] }),
    withSession(session.cookie, { 'Content-Type': 'application/json', 'X-CSRF-Token': session.csrf }));
  responseTime[name].add(res.timings.duration);
  latency[name].add(res.timings.waiting);
  propagation.add(res.status === 200 && !res.json('errors') && Boolean(res.json('data')));
}

/** Document of the module and, for custom elements, its manifest (hashed bundles are cached). */
export function openModule(name, session) {
  const paths = name === 'admin' ? ['/admin'] : [`/${name}`, `/mf/${name}/manifest.json`];
  for (const path of paths) {
    const res = http.get(`${ORIGIN}${path}`, withSession(session.cookie));
    pageTime.add(res.timings.duration);
  }
}

export function logout(session) {
  post('/bff/auth/logout', null, withSession(session.cookie, { 'X-CSRF-Token': session.csrf }));
}

export function summaryOf(script, run) {
  return (data) => {
    const { files, text } = report(script, run, data, new Date(), OUT_DIR);
    return { ...files, stdout: text };
  };
}
