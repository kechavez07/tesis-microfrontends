// Puts the pinned MediaPipe files under public/ so they are served from the app's own origin
// (FE-007, R15). The model is downloaded at build time only; every file must match
// mediapipe.lock.json or the build fails.
import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';

const root = new URL('../', import.meta.url);
const lock = JSON.parse(await readFile(new URL('mediapipe.lock.json', root), 'utf8'));
const target = new URL(`public/mediapipe/${lock.version}/`, root);
const wasm = new URL('node_modules/@mediapipe/tasks-vision/wasm/', root);

const matches = (bytes, integrity) =>
  `sha384-${createHash('sha384').update(bytes).digest('base64')}` === integrity;

async function source(name) {
  if (!name.endsWith('.tflite')) return readFile(new URL(name, wasm));
  const response = await fetch(lock.model, { signal: AbortSignal.timeout(120_000) });
  if (!response.ok) throw new Error(`model download failed: ${response.status}`);
  return Buffer.from(await response.arrayBuffer());
}

await mkdir(target, { recursive: true });
for (const [name, integrity] of Object.entries(lock.files)) {
  const file = new URL(name, target);
  const current = await readFile(file).catch(() => null);
  if (current && matches(current, integrity)) continue;
  const bytes = await source(name);
  if (!matches(bytes, integrity)) throw new Error(`integrity mismatch: ${name}`);
  await writeFile(file, bytes);
}
