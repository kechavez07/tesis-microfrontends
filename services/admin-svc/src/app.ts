import 'reflect-metadata';
import { ApolloServerPluginLandingPageDisabled } from '@apollo/server/plugin/disabled';
import { ApolloDriver, type ApolloDriverConfig } from '@nestjs/apollo';
import { type DynamicModule, Module } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { GraphQLModule } from '@nestjs/graphql';
import type { NestExpressApplication } from '@nestjs/platform-express';
import { json, type NextFunction, type Request, type Response } from 'express';
import { AdminGuard } from './auth/admin.guard';
import { internalToken } from './auth/token.middleware';
import type { DatabasePing } from './database';
import { GenericExceptionFilter } from './errors';
import { typeDefs } from './graphql/catalog';
import type { GqlContext } from './graphql/context';
import { errorLog, formatError } from './graphql/errors';
import { DATABASE, HealthController } from './health.controller';
import { requestLogger, type WriteLog } from './logging';
import { AuthSvcClient } from './users/auth-svc.client';
import { BffClient } from './users/bff.client';
import { UsersResolver } from './users/users.resolver';

export interface AppDependencies {
  database: DatabasePing;
  writeLog: WriteLog;
  bffUrl: string;
  authSvcUrl: string;
}

@Module({})
class AppModule {
  static register(deps: AppDependencies): DynamicModule {
    return {
      module: AppModule,
      imports: [
        GraphQLModule.forRoot<ApolloDriverConfig>({
          driver: ApolloDriver,
          typeDefs,
          path: '/graphql',
          context: ({ req, res }: GqlContext) => ({ req, res }),
          // R15: neither introspection nor a landing page, in any environment.
          introspection: false,
          playground: false,
          includeStacktraceInErrorResponses: false,
          formatError,
          plugins: [ApolloServerPluginLandingPageDisabled(), errorLog(deps.writeLog)],
        }),
      ],
      controllers: [HealthController],
      providers: [
        { provide: DATABASE, useValue: deps.database },
        { provide: AuthSvcClient, useValue: new AuthSvcClient(deps.authSvcUrl) },
        { provide: BffClient, useValue: new BffClient(deps.bffUrl) },
        AdminGuard,
        UsersResolver,
      ],
    };
  }
}

const parseJson = json({ limit: '100kb' });

/** Express would answer a parse error with its stack trace (R14). */
function jsonBody(req: Request, res: Response, next: NextFunction): void {
  parseJson(req, res, (error?: unknown) => {
    if (error) {
      res.status(400).json({ error: 'solicitud_invalida' });
      return;
    }
    next();
  });
}

export async function createApp(deps: AppDependencies): Promise<NestExpressApplication> {
  const app = await NestFactory.create<NestExpressApplication>(AppModule.register(deps), {
    logger: false,
    // Only /graphql reads a body, and only after the token is accepted.
    bodyParser: false,
  });
  app.disable('x-powered-by');
  app.use(requestLogger(deps.writeLog));
  app.use('/graphql', internalToken(deps.bffUrl, deps.writeLog), jsonBody);
  app.useGlobalFilters(new GenericExceptionFilter());
  await app.init();
  return app;
}
