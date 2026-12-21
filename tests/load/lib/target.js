// The measurements run only against the local environment, never the VPS (ADR-0014). The check
// is a whole-string match because k6 has no URL class.
export function localOrigin(value) {
  const match = /^(https:\/\/(?:localhost|127\.0\.0\.1)(?::\d{1,5})?)\/?$/.exec(value || 'https://localhost');
  if (!match) throw new Error('BASE_URL must be https://localhost or https://127.0.0.1');
  return match[1];
}

// Passwords, TOTP secrets and face frames are supplied by the person and never enter the
// repository (R8, R12, issue #107). Only plain absolute paths, so the prefix check holds.
export function outsideRepo(path, repoRoot) {
  if (!path?.startsWith('/') || /\/(\.{1,2})?(\/|$)/.test(path)) {
    throw new Error('input files take a plain absolute path');
  }
  if (path.startsWith(repoRoot)) throw new Error('input files must be outside the repository');
  return path;
}
