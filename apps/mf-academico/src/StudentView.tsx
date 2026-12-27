import { useQuery } from '@apollo/client/react';
import { Link, Route, Routes } from 'react-router';
import { SEMESTERS } from './messages';
import { MY_GRADES, MY_SEMESTER } from './operations';
import QueryState from './QueryState';

function Subjects() {
  const { data, error, refetch } = useQuery(MY_SEMESTER);
  if (!data) return <QueryState failed={!!error} retry={refetch} />;
  if (!data.miSemestre) return <p>No tienes un semestre asignado.</p>;
  return (
    <section>
      <h2>{SEMESTERS[data.miSemestre.semestre]}</h2>
      <ul>
        {data.miSemestre.materias.map((subject) => (
          <li key={subject.id}>
            {subject.codigo} {subject.nombre}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Grades() {
  const { data, error, refetch } = useQuery(MY_GRADES);
  if (!data) return <QueryState failed={!!error} retry={refetch} />;
  if (data.misCalificaciones.length === 0) return <p>Todavía no tienes calificaciones.</p>;
  return (
    <table>
      <caption>Mis calificaciones</caption>
      <thead>
        <tr>
          <th scope="col">Materia</th>
          <th scope="col">Semestre</th>
          <th scope="col">Nota</th>
        </tr>
      </thead>
      <tbody>
        {data.misCalificaciones.map(({ materia, nota }) => (
          <tr key={materia.id}>
            <th scope="row">{materia.nombre}</th>
            <td>{SEMESTERS[materia.semestre]}</td>
            <td>{nota.toFixed(2)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function StudentView() {
  return (
    <>
      <nav aria-label="Académico">
        <Link to="/">Mis materias</Link>
        <Link to="/calificaciones">Mis calificaciones</Link>
      </nav>
      <Routes>
        <Route path="/calificaciones" element={<Grades />} />
        <Route path="*" element={<Subjects />} />
      </Routes>
    </>
  );
}
