// CSP with a per-request nonce: edge-proxy only adds its own policy when the response has none,
// and that one would block the inline scripts Next.js needs to hydrate.
import { NextRequest, NextResponse } from 'next/server';

export function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString('base64');
  // `next dev` evaluates code to rebuild stacks; production never does.
  const evalInDev = process.env.NODE_ENV === 'development' ? " 'unsafe-eval'" : '';
  const policy = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${evalInDev}`,
    "style-src 'self'",
    "connect-src 'self'",
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join('; ');

  const headers = new Headers(request.headers);
  // Next.js reads the nonce from the request's own CSP header while rendering.
  headers.set('Content-Security-Policy', policy);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set('Content-Security-Policy', policy);
  return response;
}

// Relative to basePath; the root needs its own entry.
export const config = { matcher: ['/', '/((?!api|_next/static|_next/image).*)'] };
