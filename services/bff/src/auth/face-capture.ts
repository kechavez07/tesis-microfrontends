import { BadRequestException, PayloadTooLargeException } from '@nestjs/common';

/** R6: the only routes that take facial captures. */
export const FACE_VERIFY_PATH = '/bff/auth/face/verify';
export const FACE_ENROLL_PATH = '/bff/auth/face/enroll';
export const FACE_CAPTURE_PATHS = [FACE_VERIFY_PATH, FACE_ENROLL_PATH];
/** Same figure as `edge-proxy` (8MB, decimal). */
export const MAX_CAPTURE_BYTES = 8_000_000;
const MAX_FRAMES = 15;
const FIELDS = ['challenge_id', 'nonce', 'frames'];
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** `CapturaFacial` as the browser sends it (bff-auth.yaml). It only ever lives in memory (R8). */
export interface FaceCapture {
  challengeId: string;
  nonce: string;
  frames: Blob[];
}

export async function parseCapture(
  body: unknown,
  contentType: string | undefined,
): Promise<FaceCapture> {
  if (!Buffer.isBuffer(body) || !contentType) {
    throw new BadRequestException();
  }
  let form: FormData;
  try {
    // The platform parser works on the buffer: nothing is spooled to disk.
    form = await new Response(new Uint8Array(body), {
      headers: { 'Content-Type': contentType },
    }).formData();
  } catch {
    throw new BadRequestException();
  }
  const [challengeId, ...otherIds] = form.getAll('challenge_id');
  const [nonce, ...otherNonces] = form.getAll('nonce');
  const frames = form.getAll('frames');
  if (frames.length > MAX_FRAMES) {
    throw new PayloadTooLargeException();
  }
  if (
    [...form.keys()].some((name) => !FIELDS.includes(name)) ||
    otherIds.length > 0 ||
    otherNonces.length > 0 ||
    typeof challengeId !== 'string' ||
    !UUID.test(challengeId) ||
    typeof nonce !== 'string' ||
    nonce.length < 32 ||
    nonce.length > 128 ||
    frames.length === 0 ||
    !frames.every((frame) => typeof frame !== 'string' && frame.type === 'image/jpeg')
  ) {
    throw new BadRequestException();
  }
  return { challengeId, nonce, frames: frames as Blob[] };
}

/** `CapturaFacial` of auth-svc.yaml: `sesion_ref` and `ip` come from the bff, never the browser. */
export function toAuthSvcForm(capture: FaceCapture, sesionRef: string, ip: string): FormData {
  const form = new FormData();
  form.append('sesion_ref', sesionRef);
  form.append('challenge_id', capture.challengeId);
  form.append('nonce', capture.nonce);
  form.append('ip', ip);
  for (const frame of capture.frames) {
    // A fixed name: whatever the browser called the file is not passed on.
    form.append('frames', frame, 'frame.jpg');
  }
  return form;
}
