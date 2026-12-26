export const SESSION_COOKIE = '__Host-sid';
export const PRESESSION_COOKIE = '__Host-presid';
export const PRESESSION_TTL_SECONDS = 300;

// R1: required by the __Host- prefix too (Secure, Path=/ and no Domain).
const ATTRIBUTES = 'HttpOnly; Secure; SameSite=Strict; Path=/';

export function sessionCookie(sid: string): string {
  return `${SESSION_COOKIE}=${sid}; ${ATTRIBUTES}`;
}

export function presessionCookie(presid: string): string {
  return `${PRESESSION_COOKIE}=${presid}; ${ATTRIBUTES}; Max-Age=${PRESESSION_TTL_SECONDS}`;
}

export function expiredCookie(name: string): string {
  return `${name}=; ${ATTRIBUTES}; Max-Age=0`;
}

/** Returns the value of the exact cookie name, or undefined. */
export function readCookie(header: string | undefined, name: string): string | undefined {
  const prefix = `${name}=`;
  const pair = header
    ?.split(';')
    .map((part) => part.trim())
    .find((part) => part.startsWith(prefix));
  return pair?.slice(prefix.length) || undefined;
}
