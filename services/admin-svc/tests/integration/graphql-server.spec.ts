import { type Platform, startPlatform } from '../support/platform';

// Guards the `overrides` of package.json (PR #174): the server must boot with
// GraphQLModule.forRoot + ApolloDriver and execute a real schema-first query.
describe('GraphQL server with the overridden dependencies (R6)', () => {
  let platform: Platform;

  beforeAll(async () => {
    platform = await startPlatform();
  });

  afterAll(async () => {
    await platform.close();
  });

  it('[ADM-001] boots and executes a real query end to end', async () => {
    const response = await platform.graphql(
      await platform.token(),
      '{ usuarios { total elementos { id rol estado creadoEn } } }',
    );

    expect(response.status).toBe(200);
    expect(response.body).toEqual({
      data: {
        usuarios: {
          total: 1,
          elementos: [
            {
              id: '00000000-0000-4000-8000-000000000203',
              rol: 'ESTUDIANTE',
              estado: 'ACTIVO',
              creadoEn: '2026-12-01T10:00:00Z',
            },
          ],
        },
      },
    });
  });
});
