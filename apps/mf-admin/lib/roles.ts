// Platform roles (ADR-0022). Copied from packages/shell-contract: the image build context is
// this folder only.
export type Rol = 'ESTUDIANTE' | 'DOCENTE' | 'ADMIN';

export const ROLES: Rol[] = ['ESTUDIANTE', 'DOCENTE', 'ADMIN'];
