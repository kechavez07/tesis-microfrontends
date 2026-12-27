// Opt-in: `import type {} from '@tesis/shell-contract/global';`
import type { ShellApi } from './index';

declare global {
  interface Window {
    /** Optional on purpose: without it a module shows no data and makes no requests. */
    readonly __shell?: Readonly<ShellApi>;
  }
}
