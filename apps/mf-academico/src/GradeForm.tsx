import { useMutation } from '@apollo/client/react';
import { useId, useState, type FormEvent } from 'react';
import { errorMessage } from './messages';
import { MY_STUDENTS, SAVE_GRADE, type Subject } from './operations';

/** 0 to 10 with at most two decimals; a comma is accepted as the decimal separator. */
function parseGrade(text: string): number | null {
  const normalized = text.trim().replace(',', '.');
  if (!/^\d{1,2}(\.\d{1,2})?$/.test(normalized)) return null;
  const value = Number(normalized);
  return value <= 10 ? value : null;
}

interface Props {
  studentId: string;
  subject: Subject;
  grade: number | undefined;
  /** Element that names the student, so each field is announced with its owner. */
  describedBy: string;
}

export default function GradeForm({ studentId, subject, grade, describedBy }: Props) {
  // null: the field shows what the server holds.
  const [draft, setDraft] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [save, { loading }] = useMutation(SAVE_GRADE, {
    refetchQueries: [MY_STUDENTS],
    awaitRefetchQueries: true,
  });
  const problemId = useId();
  const value = draft ?? grade?.toFixed(2) ?? '';

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (loading) return;
    setSaved(false);
    const nota = parseGrade(value);
    if (nota === null) {
      setProblem('La nota debe estar entre 0 y 10, con dos decimales como máximo.');
      return;
    }
    setProblem(null);
    try {
      await save({
        variables: { entrada: { estudianteId: studentId, materiaId: subject.id, nota } },
      });
      setDraft(null);
      setSaved(true);
    } catch (error) {
      setProblem(errorMessage(error));
    }
  }

  return (
    <form noValidate onSubmit={(event) => void submit(event)}>
      <input
        type="text"
        inputMode="decimal"
        size={5}
        aria-label={`Nota en ${subject.nombre}`}
        aria-describedby={problem ? `${describedBy} ${problemId}` : describedBy}
        aria-invalid={problem !== null}
        value={value}
        onChange={(event) => {
          setDraft(event.target.value);
          setSaved(false);
        }}
      />
      <button type="submit" aria-label={`Guardar nota de ${subject.nombre}`} disabled={loading}>
        Guardar
      </button>
      {problem && (
        <span id={problemId} role="alert">
          {problem}
        </span>
      )}
      {saved && <span role="status">Nota guardada.</span>}
    </form>
  );
}
