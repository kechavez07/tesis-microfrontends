-- academico-db (diagram 6). References to auth-svc users are logical UUIDs (R10).
CREATE TABLE materia (
    id       UUID PRIMARY KEY,
    codigo   VARCHAR(20)  NOT NULL UNIQUE,
    nombre   VARCHAR(150) NOT NULL,
    semestre VARCHAR(10)  NOT NULL CHECK (semestre IN ('PRIMERO', 'SEGUNDO'))
);

CREATE TABLE asignacion_semestre (
    usuario_ref    UUID PRIMARY KEY,
    perfil         VARCHAR(10)  NOT NULL CHECK (perfil IN ('ESTUDIANTE', 'DOCENTE')),
    semestre       VARCHAR(10)  NOT NULL CHECK (semestre IN ('PRIMERO', 'SEGUNDO')),
    nombre         VARCHAR(150) NOT NULL,
    actualizada_en TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE calificacion (
    estudiante_ref UUID          NOT NULL,
    materia_id     UUID          NOT NULL REFERENCES materia (id),
    nota           NUMERIC(4, 2) NOT NULL CHECK (nota BETWEEN 0 AND 10),
    registrada_por UUID          NOT NULL,
    actualizada_en TIMESTAMPTZ   NOT NULL DEFAULT now(),
    PRIMARY KEY (estudiante_ref, materia_id)
);
