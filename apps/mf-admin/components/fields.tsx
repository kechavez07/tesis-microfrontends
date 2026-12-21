import { ROLES, type Rol } from '../lib/roles';
import type { Semester } from '../lib/users';

export const SEMESTER_LABELS: Record<Semester, string> = {
  PRIMERO: 'Primer semestre',
  SEGUNDO: 'Segundo semestre',
};

/** Role, plus the semester for the roles that have one. */
export function RoleFields({
  rol,
  onRolChange,
  defaultSemester = '',
}: {
  rol: Rol;
  onRolChange: (rol: Rol) => void;
  defaultSemester?: Semester | '';
}) {
  return (
    <>
      <label>
        Rol
        <select name="rol" value={rol} onChange={(event) => onRolChange(event.target.value as Rol)}>
          {ROLES.map((value) => (
            <option key={value}>{value}</option>
          ))}
        </select>
      </label>
      {rol !== 'ADMIN' && (
        <label>
          Semestre
          <select name="semestre" defaultValue={defaultSemester} required>
            <option value="">Elige un semestre</option>
            {Object.entries(SEMESTER_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      )}
    </>
  );
}
