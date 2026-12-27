'use client';

import { useCallback, useEffect, useState } from 'react';
import { isSessionEnd, messageOf } from '../lib/graphql';
import { loadSession, onSessionEnded } from '../lib/session';
import {
  changeRole,
  createUser,
  deactivateUser,
  listSemesters,
  listUsers,
  PAGE_SIZE,
  setSemester,
  type NewUser,
  type Semester,
  type User,
} from '../lib/users';
import type { Rol } from '../lib/roles';
import { CreateUserForm } from './CreateUserForm';
import { EditUserForm } from './EditUserForm';
import { UserTable } from './UserTable';

type Page = { users: User[]; total: number; semesters: Record<string, Semester> | null };
/** A second step that failed and can be repeated on its own: every one of them is idempotent. */
type Pending = { message: string; step: () => Promise<void> };

async function fetchPage(offset: number): Promise<Page> {
  const { elementos, total } = await listUsers(offset);
  // Without academico the accounts are still manageable.
  const semesters = await listSemesters(elementos).catch((error) => {
    if (isSessionEnd(error)) throw error;
    return null;
  });
  return { users: elementos, total, semesters };
}

export function UsersPanel() {
  const [offset, setOffset] = useState(0);
  const [version, setVersion] = useState(0);
  const [page, setPage] = useState<Page | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [password, setPassword] = useState<{ email: string; value: string } | null>(null);
  const [editing, setEditing] = useState<User | null>(null);
  const [busy, setBusy] = useState(false);

  const fail = useCallback((caught: unknown) => {
    if (!isSessionEnd(caught)) setError(messageOf(caught));
  }, []);

  useEffect(
    () =>
      onSessionEnded(() => {
        setPage(null);
        setPassword(null);
        setEditing(null);
        setPending(null);
        // /sso is another app, outside this zone's basePath.
        // eslint-disable-next-line @next/next/no-location-assign-relative-destination
        window.location.assign('/sso');
      }),
    [],
  );

  useEffect(() => {
    let current = true;
    async function load() {
      try {
        // The CSRF token lives in memory, so every load of the document asks for it.
        await loadSession();
        const next = await fetchPage(offset);
        if (current) setPage(next);
      } catch (caught) {
        if (current) fail(caught);
      }
    }
    void load();
    return () => {
      current = false;
    };
  }, [offset, version, fail]);

  /** Runs one action at a time and reads the list again, whatever happened. */
  async function act(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (caught) {
      fail(caught);
    } finally {
      setVersion((value) => value + 1);
      setBusy(false);
    }
  }

  async function attempt(label: string, step: () => Promise<void>) {
    try {
      await step();
      setPending(null);
    } catch (caught) {
      if (isSessionEnd(caught)) return;
      setPending({ message: `${label}: ${messageOf(caught)}`, step });
    }
  }

  async function create(input: NewUser, semester: Semester | null) {
    let created = false;
    await act(async () => {
      setPassword(null);
      const { usuario, passwordTemporal } = await createUser(input);
      created = true;
      setPassword({ email: usuario.email, value: passwordTemporal });
      if (usuario.rol !== 'ADMIN') {
        await attempt('El usuario se creó, pero falta asignar el semestre', () =>
          setSemester(usuario, semester),
        );
      }
    });
    return created;
  }

  function save(user: User, rol: Rol, semester: Semester | null) {
    return act(async () => {
      const roleChanged = rol !== user.rol;
      if (roleChanged) await changeRole(user.id, rol);
      if (roleChanged || semester !== (page?.semesters?.[user.id] ?? null)) {
        await attempt('Falta actualizar el semestre', () =>
          setSemester({ ...user, rol }, semester),
        );
      }
      setEditing(null);
    });
  }

  function deactivate(user: User) {
    return act(() =>
      attempt(`No se completó la desactivación de ${user.email}`, () => deactivateUser(user.id)),
    );
  }

  return (
    <>
      {error && <p role="alert">{error}</p>}
      {pending && (
        <div role="alert">
          <p>{pending.message}</p>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              act(async () => {
                await pending.step();
                setPending(null);
              })
            }
          >
            Reintentar
          </button>
        </div>
      )}
      {password && (
        <section aria-label="Contraseña temporal">
          <p>
            Contraseña temporal de {password.email}: <code>{password.value}</code>
          </p>
          <p>Cópiala ahora: no se puede volver a mostrar.</p>
          <button type="button" onClick={() => setPassword(null)}>
            Ocultar contraseña
          </button>
        </section>
      )}
      <CreateUserForm busy={busy || !page} onCreate={create} />
      {editing && (
        <EditUserForm
          key={editing.id}
          user={editing}
          semester={page?.semesters?.[editing.id]}
          busy={busy}
          onSave={(rol, semester) => save(editing, rol, semester)}
          onCancel={() => setEditing(null)}
        />
      )}
      {!page && !error && <p role="status">Cargando usuarios…</p>}
      {page && (
        <>
          <UserTable
            users={page.users}
            semesters={page.semesters}
            busy={busy}
            onEdit={setEditing}
            onDeactivate={deactivate}
          />
          <nav aria-label="Páginas de usuarios">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset(offset - PAGE_SIZE)}
            >
              Anterior
            </button>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= page.total}
              onClick={() => setOffset(offset + PAGE_SIZE)}
            >
              Siguiente
            </button>
          </nav>
        </>
      )}
    </>
  );
}
