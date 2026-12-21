'use client';

import { useState, type FormEvent } from 'react';
import type { Rol } from '../lib/roles';
import type { Semester, User } from '../lib/users';
import { RoleFields } from './fields';

export function EditUserForm({
  user,
  semester,
  busy,
  onSave,
  onCancel,
}: {
  user: User;
  semester: Semester | undefined;
  busy: boolean;
  onSave: (rol: Rol, semester: Semester | null) => void;
  onCancel: () => void;
}) {
  const [rol, setRol] = useState<Rol>(user.rol);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    onSave(rol, (data.get('semestre') as Semester | null) || null);
  }

  return (
    <form aria-label={`Editar ${user.email}`} onSubmit={submit}>
      <h2>Editar {user.email}</h2>
      <RoleFields rol={rol} onRolChange={setRol} defaultSemester={semester} />
      {rol !== user.rol && <p>Al cambiar el rol se cierran todas las sesiones del usuario.</p>}
      <button type="submit" disabled={busy}>
        Guardar
      </button>
      <button type="button" onClick={onCancel}>
        Cancelar
      </button>
    </form>
  );
}
