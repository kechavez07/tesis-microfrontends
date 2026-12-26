import type { ShellApi } from '@tesis/shell-contract';
import type {} from '@tesis/shell-contract/global';

/** Read on demand: without the shell the module shows no data and makes no requests. */
export function shell(): Readonly<ShellApi> | undefined {
  return window.__shell;
}
