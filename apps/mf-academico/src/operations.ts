// Operations and result types of contracts/graphql/academico.graphql (R6).
import { gql, type TypedDocumentNode } from '@apollo/client';

export type Semester = 'PRIMERO' | 'SEGUNDO';

export type Subject = { id: string; codigo: string; nombre: string };

export type Grade = { materia: { id: string }; nota: number };

export type Student = { id: string; nombre: string; calificaciones: Grade[] };

export const MY_SEMESTER: TypedDocumentNode<{
  miSemestre: { semestre: Semester; materias: Subject[] } | null;
}> = gql`
  query MiSemestre {
    miSemestre {
      semestre
      materias {
        id
        codigo
        nombre
      }
    }
  }
`;

export const MY_GRADES: TypedDocumentNode<{
  misCalificaciones: { nota: number; materia: Subject & { semestre: Semester } }[];
}> = gql`
  query MisCalificaciones {
    misCalificaciones {
      nota
      materia {
        id
        codigo
        nombre
        semestre
      }
    }
  }
`;

export const MY_STUDENTS: TypedDocumentNode<
  { estudiantesDeMiSemestre: { total: number; elementos: Student[] } },
  { limite: number; desplazamiento: number }
> = gql`
  query EstudiantesDeMiSemestre($limite: Int, $desplazamiento: Int) {
    estudiantesDeMiSemestre(limite: $limite, desplazamiento: $desplazamiento) {
      total
      elementos {
        id
        nombre
        calificaciones {
          nota
          materia {
            id
          }
        }
      }
    }
  }
`;

export const SAVE_GRADE: TypedDocumentNode<
  { registrarCalificacion: { nota: number } },
  { entrada: { estudianteId: string; materiaId: string; nota: number } }
> = gql`
  mutation RegistrarCalificacion($entrada: EntradaCalificacion!) {
    registrarCalificacion(entrada: $entrada) {
      nota
    }
  }
`;
