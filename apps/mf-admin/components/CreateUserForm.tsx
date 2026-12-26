'use client';

import { useState, type FormEvent } from 'react';
import type { Rol } from '../lib/roles';
import type { NewUser, Semester } from '../lib/users';
import { RoleFields } from './fields';

export function CreateUserForm({
  busy,
  onCreate,
}: {
  busy: boolean;
  /** Resolves to true once the user exists, so the form can be cleared. */
  onCreate: (user: NewUser, semester: Semester | null) => Promise<boolean>;
}) {
  const [rol, setRol] = useState<Rol>('ESTUDIANTE');

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const created = await onCreate(
      {
        email: String(data.get('email')).trim(),
        nombreCompleto: String(data.get('nombreCompleto')).trim(),
        rol,
      },
      (data.get('semestre') as Semester | null) || null,
    );
    if (created) form.reset();
  }

  return (
    <form aria-label="Crear usuario" onSubmit={submit}>
      <h2>Crear usuario</h2>
      <label>
        Correo
        <input name="email" type="email" maxLength={254} autoComplete="off" required />
      </label>
      <label>
        Nombre completo
        <input name="nombreCompleto" maxLength={150} autoComplete="off" required />
      </label>
      <RoleFields rol={rol} onRolChange={setRol} />
      <button type="submit" disabled={busy}>
        Crear
      </button>
    </form>
  );
}
