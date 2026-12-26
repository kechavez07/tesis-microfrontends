// Unit tests for the pure helpers of the k6 scripts: node --test tests/load/pruebas/*.test.mjs
import assert from 'node:assert/strict';
import { createHmac } from 'node:crypto';
import { test } from 'node:test';

import { base32Decode, totpCode, stepAt } from '../lib/totp.js';
import { framesFor, multipart } from '../lib/multipart.js';
import { localOrigin, outsideRepo } from '../lib/target.js';
import { report } from '../lib/summary.js';

const hmacHex = (key, data) => createHmac('sha1', Buffer.from(key)).update(Buffer.from(data)).digest('hex');
// RFC 6238 appendix B: ASCII "12345678901234567890" in base32, SHA-1, truncated to 6 digits.
const RFC_SECRET = 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ';

test('generates the RFC 6238 codes', () => {
  const key = base32Decode(RFC_SECRET);
  for (const [seconds, code] of [[59, '287082'], [1111111109, '081804'], [2000000000, '279037']]) {
    assert.equal(totpCode(key, stepAt(seconds * 1000), hmacHex), code);
  }
});

test('rejects a secret that is not base32 without echoing it', () => {
  assert.throws(() => base32Decode('abc!01'), (e) => !e.message.includes('abc!01'));
});

test('accepts only local targets', () => {
  assert.equal(localOrigin(undefined), 'https://localhost');
  assert.equal(localOrigin('https://127.0.0.1:8443/'), 'https://127.0.0.1:8443');
  for (const url of ['https://demo.example.org', 'https://localhost.example.org',
    'https://localhost@example.org', 'http://localhost']) {
    assert.throws(() => localOrigin(url), url);
  }
});

test('takes input files only from outside the repository', () => {
  assert.equal(outsideRepo('/home/u/datos/a.jpg', '/home/u/repo/'), '/home/u/datos/a.jpg');
  assert.equal(outsideRepo('/home/u/repo-datos/a.jpg', '/home/u/repo/'), '/home/u/repo-datos/a.jpg');
  for (const path of ['a.jpg', '../a.jpg', undefined, '/home/u/repo/tests/load/a.jpg',
    '/home/u/datos/../repo/a.jpg', '/home/u//repo/a.jpg', '/home/u/./repo/a.jpg']) {
    assert.throws(() => outsideRepo(path, '/home/u/repo/'), String(path));
  }
});

test('orders the frames by the gestures of the challenge', () => {
  const byGesture = { blink: ['b1', 'b2'], turn_left: ['l1'] };
  assert.deepEqual(framesFor('Girar la cabeza a la izquierda y luego parpadear', byGesture), ['l1', 'b1', 'b2']);
  // #68 rewords the blink gesture; both wordings are accepted while it lands.
  assert.deepEqual(framesFor('Cerrar los ojos un momento y luego girar la cabeza a la izquierda', byGesture),
    ['b1', 'b2', 'l1']);
  assert.throws(() => framesFor('Parpadear y luego sonreír', byGesture), /smile/);
  assert.throws(() => framesFor('Bailar', byGesture));
  assert.throws(() => framesFor('Parpadear', { blink: Array(16).fill('x') }), /15/);
});

test('builds a multipart body with one part per frame', async () => {
  const { body, contentType } = multipart({ challenge_id: 'c', nonce: 'n' },
    [new Uint8Array([0xff, 0xd8, 1]).buffer, new Uint8Array([0xff, 0xd8, 2]).buffer]);
  const form = await new Response(body, { headers: { 'content-type': contentType } }).formData();
  assert.equal(form.get('challenge_id'), 'c');
  assert.equal(form.get('nonce'), 'n');
  const frames = form.getAll('frames');
  assert.equal(frames.length, 2);
  assert.equal(frames[0].type, 'image/jpeg');
  assert.deepEqual([...new Uint8Array(await frames[1].arrayBuffer())], [0xff, 0xd8, 2]);
});

test('the report never carries setup data and keeps p50 and p95', () => {
  const data = {
    setup_data: { sessions: [{ cookie: 'opaque-secret' }] },
    metrics: {
      respuesta_academico: { type: 'trend', values: { med: 10, 'p(95)': 30, count: 4 } },
      sesion_propagada: { type: 'rate', values: { rate: 0.5, passes: 1, fails: 1 } },
      data_sent: { type: 'counter', values: { count: 9 } },
    },
  };
  const out = report('navegacion', { vus: 1 }, data, new Date('2026-12-21T10:00:00.123Z'), 'out');
  const [path, json] = Object.entries(out.files)[0];
  assert.equal(path, 'out/k6-navegacion-vus1-2026-12-21T10-00-00-123Z.json');
  assert.ok(!(json + out.text).includes('opaque-secret'));
  const metrics = JSON.parse(json).metricas;
  assert.equal(metrics.respuesta_academico.p50, 10);
  assert.equal(metrics.respuesta_academico.p95, 30);
  assert.equal(metrics.sesion_propagada.tasa, 0.5);
  assert.equal(metrics.sesion_propagada.n, 2);
  assert.equal(metrics.data_sent, undefined);
});
