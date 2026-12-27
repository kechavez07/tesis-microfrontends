import type { TypedDocumentNode as DocumentNode } from '@graphql-typed-document-node/core';
/** Internal type. DO NOT USE DIRECTLY. */
type Exact<T extends { [key: string]: unknown }> = { [K in keyof T]: T[K] };
/** Internal type. DO NOT USE DIRECTLY. */
export type Incremental<T> =
  T | { [P in keyof T]?: P extends ' $fragmentName' | '__typename' ? T[P] : never };
export type EstadoReserva = 'ACTIVA' | 'CANCELADA';

export type LibrosQueryVariables = Exact<{
  busqueda?: string | null | undefined;
  limite?: number | null | undefined;
}>;

export type LibrosQuery = {
  libros: {
    total: number;
    elementos: Array<{
      codigo: string;
      titulo: string;
      autor: string;
      ejemplares: number;
      disponibles: number;
    }>;
  };
};

export type ReservarMutationVariables = Exact<{
  codigoLibro: string;
}>;

export type ReservarMutation = { reservar: { id: string; estado: EstadoReserva } };

export type MisReservasQueryVariables = Exact<{
  limite?: number | null | undefined;
}>;

export type MisReservasQuery = {
  misReservas: Array<{
    id: string;
    estado: EstadoReserva;
    creadaEn: string;
    canceladaEn: string | null;
    libro: { codigo: string; titulo: string };
  }>;
};

export type CancelarReservaMutationVariables = Exact<{
  id: string | number;
}>;

export type CancelarReservaMutation = {
  cancelarReserva: { id: string; estado: EstadoReserva; canceladaEn: string | null };
};

export const LibrosDocument = {
  kind: 'Document',
  definitions: [
    {
      kind: 'OperationDefinition',
      operation: 'query',
      name: { kind: 'Name', value: 'Libros' },
      variableDefinitions: [
        {
          kind: 'VariableDefinition',
          variable: { kind: 'Variable', name: { kind: 'Name', value: 'busqueda' } },
          type: { kind: 'NamedType', name: { kind: 'Name', value: 'String' } },
        },
        {
          kind: 'VariableDefinition',
          variable: { kind: 'Variable', name: { kind: 'Name', value: 'limite' } },
          type: { kind: 'NamedType', name: { kind: 'Name', value: 'Int' } },
        },
      ],
      selectionSet: {
        kind: 'SelectionSet',
        selections: [
          {
            kind: 'Field',
            name: { kind: 'Name', value: 'libros' },
            arguments: [
              {
                kind: 'Argument',
                name: { kind: 'Name', value: 'busqueda' },
                value: { kind: 'Variable', name: { kind: 'Name', value: 'busqueda' } },
              },
              {
                kind: 'Argument',
                name: { kind: 'Name', value: 'limite' },
                value: { kind: 'Variable', name: { kind: 'Name', value: 'limite' } },
              },
            ],
            selectionSet: {
              kind: 'SelectionSet',
              selections: [
                { kind: 'Field', name: { kind: 'Name', value: 'total' } },
                {
                  kind: 'Field',
                  name: { kind: 'Name', value: 'elementos' },
                  selectionSet: {
                    kind: 'SelectionSet',
                    selections: [
                      { kind: 'Field', name: { kind: 'Name', value: 'codigo' } },
                      { kind: 'Field', name: { kind: 'Name', value: 'titulo' } },
                      { kind: 'Field', name: { kind: 'Name', value: 'autor' } },
                      { kind: 'Field', name: { kind: 'Name', value: 'ejemplares' } },
                      { kind: 'Field', name: { kind: 'Name', value: 'disponibles' } },
                    ],
                  },
                },
              ],
            },
          },
        ],
      },
    },
  ],
} as unknown as DocumentNode<LibrosQuery, LibrosQueryVariables>;
export const ReservarDocument = {
  kind: 'Document',
  definitions: [
    {
      kind: 'OperationDefinition',
      operation: 'mutation',
      name: { kind: 'Name', value: 'Reservar' },
      variableDefinitions: [
        {
          kind: 'VariableDefinition',
          variable: { kind: 'Variable', name: { kind: 'Name', value: 'codigoLibro' } },
          type: {
            kind: 'NonNullType',
            type: { kind: 'NamedType', name: { kind: 'Name', value: 'String' } },
          },
        },
      ],
      selectionSet: {
        kind: 'SelectionSet',
        selections: [
          {
            kind: 'Field',
            name: { kind: 'Name', value: 'reservar' },
            arguments: [
              {
                kind: 'Argument',
                name: { kind: 'Name', value: 'codigoLibro' },
                value: { kind: 'Variable', name: { kind: 'Name', value: 'codigoLibro' } },
              },
            ],
            selectionSet: {
              kind: 'SelectionSet',
              selections: [
                { kind: 'Field', name: { kind: 'Name', value: 'id' } },
                { kind: 'Field', name: { kind: 'Name', value: 'estado' } },
              ],
            },
          },
        ],
      },
    },
  ],
} as unknown as DocumentNode<ReservarMutation, ReservarMutationVariables>;
export const MisReservasDocument = {
  kind: 'Document',
  definitions: [
    {
      kind: 'OperationDefinition',
      operation: 'query',
      name: { kind: 'Name', value: 'MisReservas' },
      variableDefinitions: [
        {
          kind: 'VariableDefinition',
          variable: { kind: 'Variable', name: { kind: 'Name', value: 'limite' } },
          type: { kind: 'NamedType', name: { kind: 'Name', value: 'Int' } },
        },
      ],
      selectionSet: {
        kind: 'SelectionSet',
        selections: [
          {
            kind: 'Field',
            name: { kind: 'Name', value: 'misReservas' },
            arguments: [
              {
                kind: 'Argument',
                name: { kind: 'Name', value: 'limite' },
                value: { kind: 'Variable', name: { kind: 'Name', value: 'limite' } },
              },
            ],
            selectionSet: {
              kind: 'SelectionSet',
              selections: [
                { kind: 'Field', name: { kind: 'Name', value: 'id' } },
                { kind: 'Field', name: { kind: 'Name', value: 'estado' } },
                { kind: 'Field', name: { kind: 'Name', value: 'creadaEn' } },
                { kind: 'Field', name: { kind: 'Name', value: 'canceladaEn' } },
                {
                  kind: 'Field',
                  name: { kind: 'Name', value: 'libro' },
                  selectionSet: {
                    kind: 'SelectionSet',
                    selections: [
                      { kind: 'Field', name: { kind: 'Name', value: 'codigo' } },
                      { kind: 'Field', name: { kind: 'Name', value: 'titulo' } },
                    ],
                  },
                },
              ],
            },
          },
        ],
      },
    },
  ],
} as unknown as DocumentNode<MisReservasQuery, MisReservasQueryVariables>;
export const CancelarReservaDocument = {
  kind: 'Document',
  definitions: [
    {
      kind: 'OperationDefinition',
      operation: 'mutation',
      name: { kind: 'Name', value: 'CancelarReserva' },
      variableDefinitions: [
        {
          kind: 'VariableDefinition',
          variable: { kind: 'Variable', name: { kind: 'Name', value: 'id' } },
          type: {
            kind: 'NonNullType',
            type: { kind: 'NamedType', name: { kind: 'Name', value: 'ID' } },
          },
        },
      ],
      selectionSet: {
        kind: 'SelectionSet',
        selections: [
          {
            kind: 'Field',
            name: { kind: 'Name', value: 'cancelarReserva' },
            arguments: [
              {
                kind: 'Argument',
                name: { kind: 'Name', value: 'id' },
                value: { kind: 'Variable', name: { kind: 'Name', value: 'id' } },
              },
            ],
            selectionSet: {
              kind: 'SelectionSet',
              selections: [
                { kind: 'Field', name: { kind: 'Name', value: 'id' } },
                { kind: 'Field', name: { kind: 'Name', value: 'estado' } },
                { kind: 'Field', name: { kind: 'Name', value: 'canceladaEn' } },
              ],
            },
          },
        ],
      },
    },
  ],
} as unknown as DocumentNode<CancelarReservaMutation, CancelarReservaMutationVariables>;
