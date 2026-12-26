// RFC 6238 with the parameters of auth-svc (HMAC-SHA1, 6 digits, 30 s step). The HMAC is
// injected so the same code runs in k6 and in node.
export const STEP_S = 30;
const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';

export function base32Decode(text) {
  const clean = text.trim().replace(/=+$/, '').toUpperCase();
  const bytes = [];
  let buffer = 0;
  let bits = 0;
  for (const char of clean) {
    const value = ALPHABET.indexOf(char);
    if (value < 0) throw new Error('the TOTP secret is not valid base32'); // never echo it (R11)
    buffer = ((buffer << 5) | value) & 0xfff;
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((buffer >> bits) & 0xff);
    }
  }
  return new Uint8Array(bytes).buffer;
}

export const stepAt = (milliseconds) => Math.floor(milliseconds / 1000 / STEP_S);

export function totpCode(key, step, hmacHex) {
  const counter = new ArrayBuffer(8);
  new DataView(counter).setUint32(4, step);
  const digest = hmacHex(key, counter);
  const offset = parseInt(digest.slice(-1), 16);
  const truncated = parseInt(digest.slice(offset * 2, offset * 2 + 8), 16) & 0x7fffffff;
  return String(truncated % 1000000).padStart(6, '0');
}
