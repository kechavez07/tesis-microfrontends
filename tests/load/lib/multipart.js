// Body of /bff/auth/face/verify: one `frames` part per JPEG. Built by hand because the usual k6
// helper is loaded from a CDN (R15). Everything stays in memory (R8).

// Spanish wording of bio-svc's gestures (services/bio-svc/app/challenges.py).
const GESTURES = {
  parpadear: 'blink',
  // The blink wording of ADR-0017 (#68).
  'cerrar los ojos un momento': 'blink',
  'sonreír': 'smile',
  'girar la cabeza a la izquierda': 'turn_left',
  'girar la cabeza a la derecha': 'turn_right',
};
const MAX_FRAMES = 15; // contracts/openapi/bff-auth.yaml, CapturaFacial

export function framesFor(instruction, byGesture) {
  const frames = instruction.toLowerCase().split(' y luego ').flatMap((wording) => {
    const gesture = GESTURES[wording];
    if (!gesture) throw new Error('unknown gesture in the challenge instruction');
    if (!byGesture[gesture]?.length) throw new Error(`no frames for the gesture ${gesture}`);
    return byGesture[gesture];
  });
  if (frames.length > MAX_FRAMES) throw new Error(`a capture takes at most ${MAX_FRAMES} frames`);
  return frames;
}

// k6 has no TextEncoder; every text written here is ASCII.
const ascii = (text) => Uint8Array.from(text, (char) => char.charCodeAt(0));

export function multipart(fields, frames) {
  const boundary = `k6-${Date.now().toString(16)}-${Math.floor(Math.random() * 1e9).toString(16)}`;
  const chunks = [];
  const part = (headers, content) =>
    chunks.push(ascii(`--${boundary}\r\n${headers}\r\n\r\n`), content, ascii('\r\n'));
  for (const [name, value] of Object.entries(fields)) {
    part(`Content-Disposition: form-data; name="${name}"`, ascii(value));
  }
  frames.forEach((frame, i) => part(
    `Content-Disposition: form-data; name="frames"; filename="${i}.jpg"\r\nContent-Type: image/jpeg`,
    new Uint8Array(frame),
  ));
  chunks.push(ascii(`--${boundary}--\r\n`));

  const body = new Uint8Array(chunks.reduce((total, chunk) => total + chunk.length, 0));
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.length;
  }
  return { body: body.buffer, contentType: `multipart/form-data; boundary=${boundary}` };
}
