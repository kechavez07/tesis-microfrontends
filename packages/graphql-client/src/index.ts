// Apollo adapter of contracts/shell-api.md for the mounted React modules. One endpoint per module
// (ADR-0011). The CSRF token is read from the shell on every request and never stored (R1).
import { ApolloClient, ApolloLink, HttpLink, InMemoryCache, ServerError } from '@apollo/client';
import { SetContextLink } from '@apollo/client/link/context';
import { ErrorLink } from '@apollo/client/link/error';
import type { ShellApi } from '@tesis/shell-contract';

export type Modulo = 'admin' | 'academico' | 'biblioteca';

export function createGraphQLClient(modulo: Modulo, shell: Readonly<ShellApi>): ApolloClient {
  const csrf = new SetContextLink(({ headers }) => {
    const token = shell.getCsrfToken();
    return { headers: { ...headers, ...(token && { 'X-CSRF-Token': token }) } };
  });
  // 401 is the end of the session; 403 never is. The shell publishes session:ended.
  const sessionEnded = new ErrorLink(({ error }) => {
    // The request already failed with the 401; a rejected logout adds nothing the view can show.
    if (ServerError.is(error) && error.statusCode === 401) void shell.logout().catch(() => {});
  });
  const http = new HttpLink({ uri: `/graphql/${modulo}`, credentials: 'include' });

  return new ApolloClient({
    link: ApolloLink.from([sessionEnded, csrf, http]),
    cache: new InMemoryCache(),
  });
}
