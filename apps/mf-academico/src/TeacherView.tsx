import { useQuery } from '@apollo/client/react';
import { useState } from 'react';
import GradeForm from './GradeForm';
import { SEMESTERS } from './messages';
import { MY_SEMESTER, MY_STUDENTS, type Student, type Subject } from './operations';
import QueryState from './QueryState';

const PAGE_SIZE = 20;

function StudentGrades({ student, subjects }: { student: Student; subjects: Subject[] }) {
  const captionId = `student-${student.id}`;
  return (
    <table>
      <caption id={captionId}>{student.nombre}</caption>
      <thead>
        <tr>
          <th scope="col">Materia</th>
          <th scope="col">Nota (0 a 10)</th>
        </tr>
      </thead>
      <tbody>
        {subjects.map((subject) => (
          <tr key={subject.id}>
            <th scope="row">{subject.nombre}</th>
            <td>
              <GradeForm
                studentId={student.id}
                subject={subject}
                grade={student.calificaciones.find((g) => g.materia.id === subject.id)?.nota}
                describedBy={captionId}
              />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Students({ subjects }: { subjects: Subject[] }) {
  const [offset, setOffset] = useState(0);
  const { data, error, refetch } = useQuery(MY_STUDENTS, {
    variables: { limite: PAGE_SIZE, desplazamiento: offset },
  });
  if (!data) return <QueryState failed={!!error} retry={refetch} />;
  const { elementos, total } = data.estudiantesDeMiSemestre;
  if (total === 0) return <p>No hay estudiantes en tu semestre.</p>;
  return (
    <>
      {elementos.map((student) => (
        <StudentGrades key={student.id} student={student} subjects={subjects} />
      ))}
      {total > PAGE_SIZE && (
        <nav aria-label="Páginas de estudiantes">
          <button
            type="button"
            disabled={offset === 0}
            onClick={() => setOffset(offset - PAGE_SIZE)}
          >
            Anterior
          </button>
          <button
            type="button"
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Siguiente
          </button>
        </nav>
      )}
    </>
  );
}

export default function TeacherView() {
  const { data, error, refetch } = useQuery(MY_SEMESTER);
  if (!data) return <QueryState failed={!!error} retry={refetch} />;
  if (!data.miSemestre) return <p>No tienes un semestre asignado.</p>;
  return (
    <section>
      <h2>{SEMESTERS[data.miSemestre.semestre]}</h2>
      <Students subjects={data.miSemestre.materias} />
    </section>
  );
}
