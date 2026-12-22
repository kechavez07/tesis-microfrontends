// In-memory double of /graphql/academico: it executes every operation against the contract SDL, so
// a query or a response outside contracts/graphql/academico.graphql fails the test (R6).
import { readFileSync } from 'node:fs';
import { buildSchema, graphql, GraphQLError } from 'graphql';
import { vi } from 'vitest';

export const SCHEMA_PATH = 'tests/fixtures/academico.graphql';

const schema = buildSchema(readFileSync(SCHEMA_PATH, 'utf8'));

export type Subject = { id: string; codigo: string; nombre: string; semestre: string };
export type Grade = {
  estudianteId: string;
  materia: Subject;
  nota: number;
  actualizadaEn: string;
};
export type Student = { id: string; nombre: string; calificaciones: Grade[] };

const subject = (id: string, codigo: string, nombre: string): Subject => ({
  id,
  codigo,
  nombre,
  semestre: 'PRIMERO',
});

export const SUBJECTS = [
  subject('m1', 'S1-PROG1', 'Programación I'),
  subject('m2', 'S1-CALC1', 'Cálculo I'),
  subject('m3', 'S1-DISC', 'Matemática Discreta'),
  subject('m4', 'S1-COMU', 'Comunicación Oral y Escrita'),
];

export const grade = (estudianteId: string, materia: Subject, nota: number): Grade => ({
  estudianteId,
  materia,
  nota,
  actualizadaEn: '2026-12-21T12:00:00Z',
});

export interface Data {
  semester: { semestre: string; materias: Subject[] } | null;
  grades: Grade[];
  students: Student[];
}

export interface Call {
  url: string;
  operation: string;
  variables: Record<string, unknown>;
  headers: Headers;
  credentials: RequestCredentials | undefined;
}

const MESSAGES: Record<string, string> = {
  FORBIDDEN: 'Operación no permitida',
  BAD_USER_INPUT: 'Solicitud no válida',
};

export function fakeBff(initial: Partial<Data> = {}) {
  const data: Data = { semester: null, grades: [], students: [], ...initial };
  const calls: Call[] = [];
  const failures = new Map<string, string>();
  let status = 200;
  let hold = false;

  const fail = (operation: string) => {
    const code = failures.get(operation);
    if (code) throw new GraphQLError(MESSAGES[code]!, { extensions: { code } });
  };

  const rootValue = {
    miSemestre: () => (fail('miSemestre'), data.semester),
    misCalificaciones: () => (fail('misCalificaciones'), data.grades),
    estudiantesDeMiSemestre: ({ limite, desplazamiento }: Record<string, number>) => {
      fail('estudiantesDeMiSemestre');
      return {
        elementos: data.students.slice(desplazamiento!, desplazamiento! + limite!),
        total: data.students.length,
      };
    },
    registrarCalificacion: ({ entrada }: { entrada: Record<string, unknown> }) => {
      fail('registrarCalificacion');
      const { estudianteId, materiaId, nota } = entrada as {
        estudianteId: string;
        materiaId: string;
        nota: number;
      };
      const student = data.students.find((s) => s.id === estudianteId)!;
      const next = grade(
        estudianteId,
        SUBJECTS.find((m) => m.id === materiaId)!,
        nota,
      );
      student.calificaciones = [
        ...student.calificaciones.filter((c) => c.materia.id !== materiaId),
        next,
      ];
      return next;
    },
  };

  const fetch = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const body = JSON.parse(String(init.body)) as {
      query: string;
      operationName: string;
      variables?: Record<string, unknown>;
    };
    calls.push({
      url: String(input),
      operation: body.operationName,
      variables: body.variables ?? {},
      headers: new Headers(init.headers),
      credentials: init.credentials,
    });
    if (hold) return new Promise<Response>(() => {});
    if (status !== 200) return new Response('{}', { status });
    const result = await graphql({
      schema,
      source: body.query,
      rootValue,
      variableValues: body.variables,
    });
    return Response.json(result);
  });

  return {
    data,
    calls,
    fetch,
    failWith: (operation: string, code: 'FORBIDDEN' | 'BAD_USER_INPUT') =>
      failures.set(operation, code),
    respondWith: (next: number) => {
      status = next;
    },
    holdResponses: () => {
      hold = true;
    },
    mutations: () => calls.filter((call) => call.operation === 'RegistrarCalificacion'),
  };
}
