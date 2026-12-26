import type { Identity, NewPresession } from '../../src/session/session.service';

// Fictitious identifiers only.
export const USER_ID = '11111111-1111-4111-8111-111111111111';
export const OTHER_USER_ID = '22222222-2222-4222-8222-222222222222';
export const SESSION_REF = '33333333-3333-4333-8333-333333333333';

export const presession: NewPresession = {
  usuarioRef: USER_ID,
  sesionRef: SESSION_REF,
  siguienteFactor: 'TOTP',
};

export const identity: Identity = {
  usuarioId: USER_ID,
  nombre: 'Persona Ficticia',
  roles: ['ESTUDIANTE'],
  amr: ['pwd', 'otp'],
  estado: 'ACTIVA',
};
