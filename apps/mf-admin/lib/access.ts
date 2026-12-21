// Server only. Decides access to /admin from GET /bff/session over net-app. The incoming session
// cookie is forwarded to the bff and nowhere else; it is never stored or logged (R1, R11).
import { cookies } from 'next/headers';

const SESSION_COOKIE = '__Host-sid';

export type Access = 'admin' | 'forbidden' | 'signed-out' | 'unavailable';

export async function readAccess(): Promise<Access> {
  const sid = (await cookies()).get(SESSION_COOKIE);
  if (!sid) return 'signed-out';
  try {
    const bff = process.env.BFF_URL ?? 'http://bff:3000';
    const response = await fetch(`${bff}/bff/session`, {
      headers: { Cookie: `${SESSION_COOKIE}=${sid.value}` },
      cache: 'no-store',
    });
    if (response.status === 401) return 'signed-out';
    if (!response.ok) return 'unavailable';
    const session = (await response.json()) as { estado: string; roles: string[] };
    if (session.estado !== 'ACTIVA') return 'signed-out';
    return session.roles.includes('ADMIN') ? 'admin' : 'forbidden';
  } catch {
    return 'unavailable';
  }
}
