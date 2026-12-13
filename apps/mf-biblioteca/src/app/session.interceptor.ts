import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { CANAL_AUTH, type SessionEvent } from '@tesis/shell-contract';
import { tap, throwError } from 'rxjs';
import { shell } from './shell';

function publishSessionExpired(): void {
  const event: SessionEvent = { type: 'session:ended', reason: 'expired' };
  // A channel of its own, so the shell receives it in this tab as well as in the others.
  const channel = new BroadcastChannel(CANAL_AUTH);
  channel.postMessage(event);
  channel.close();
}

/** Adapter of contracts/shell-api.md for Angular. */
export const sessionInterceptor: HttpInterceptorFn = (request, next) => {
  const api = shell();
  if (!api) return throwError(() => new Error('Shell not available'));
  // Resolved like the browser does it: `//host` and `/\host` are other origins too.
  if (new URL(request.url, location.origin).origin !== location.origin) return next(request);

  const token = api.getCsrfToken();
  const authenticated = request.clone({
    withCredentials: true,
    setHeaders: token ? { 'X-CSRF-Token': token } : {},
  });
  return next(authenticated).pipe(
    tap({
      error: (error: unknown) => {
        if (error instanceof HttpErrorResponse && error.status === 401) publishSessionExpired();
      },
    }),
  );
};
