// Module registry compiled into the shell (contracts/manifiesto.md). Roles never come from a
// manifest: a module does not decide who may load it.
import type { Rol } from '@tesis/shell-contract';
import type { ModuleName } from './loader';

export interface ElementModule {
  nombre: ModuleName;
  elemento: string;
  prefijo: string;
  etiqueta: string;
  roles: readonly Rol[];
}

export const MODULES: Record<ModuleName, ElementModule> = {
  academico: {
    nombre: 'academico',
    elemento: 'mf-academico',
    prefijo: '/academico',
    etiqueta: 'Académico',
    roles: ['ESTUDIANTE', 'DOCENTE'],
  },
  biblioteca: {
    nombre: 'biblioteca',
    elemento: 'mf-biblioteca',
    prefijo: '/biblioteca',
    etiqueta: 'Biblioteca',
    roles: ['ESTUDIANTE', 'DOCENTE'],
  },
};

/** A screen of the shell itself, for every role. */
export const ACCOUNT_ROUTE = {
  prefijo: '/mi-cuenta',
  etiqueta: 'Mi cuenta',
};

/** Its own document (Next.js zone): reached by document navigation only. */
export const ADMIN_ROUTE = {
  prefijo: '/admin',
  etiqueta: 'Administración',
  roles: ['ADMIN'] as readonly Rol[],
};
