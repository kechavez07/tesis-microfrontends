'use client';

import { useState } from 'react';
import type { Semester, User } from '../lib/users';
import { SEMESTER_LABELS } from './fields';

export function UserTable({
  users,
  semesters,
  busy,
  onEdit,
  onDeactivate,
}: {
  users: User[];
  /** null when academico could not be read. */
  semesters: Record<string, Semester> | null;
  busy: boolean;
  onEdit: (user: User) => void;
  onDeactivate: (user: User) => void;
}) {
  const [confirming, setConfirming] = useState<string | null>(null);

  function semesterOf(user: User) {
    if (user.rol === 'ADMIN') return '—';
    if (!semesters) return 'No disponible';
    const semester = semesters[user.id];
    return semester ? SEMESTER_LABELS[semester] : 'Sin semestre';
  }

  return (
    <table>
      <caption>Usuarios</caption>
      <thead>
        <tr>
          {['Correo', 'Nombre', 'Rol', 'Estado', 'Semestre', 'Acciones'].map((title) => (
            <th key={title} scope="col">
              {title}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {users.map((user) => (
          <tr key={user.id}>
            <td>{user.email}</td>
            <td>{user.nombreCompleto}</td>
            <td>{user.rol}</td>
            <td>{user.estado}</td>
            <td>{semesterOf(user)}</td>
            <td>
              <button type="button" disabled={busy} onClick={() => onEdit(user)}>
                Editar
              </button>
              {confirming === user.id ? (
                <>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      setConfirming(null);
                      onDeactivate(user);
                    }}
                  >
                    Confirmar desactivación
                  </button>
                  <button type="button" onClick={() => setConfirming(null)}>
                    Cancelar
                  </button>
                </>
              ) : (
                <button type="button" disabled={busy} onClick={() => setConfirming(user.id)}>
                  {/* A failed revocation leaves the account SUSPENDIDO with live sessions. */}
                  {user.estado === 'SUSPENDIDO' ? 'Repetir desactivación' : 'Desactivar'}
                </button>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
