import 'reflect-metadata';
import { type DynamicModule, Module, type Type } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { ExpressAdapter, type NestExpressApplication } from '@nestjs/platform-express';
import express from 'express';
import { GenericExceptionFilter } from './errors';
import { HealthController, REDIS, type RedisPing } from './health.controller';
import { requestLogger, type WriteLog } from './logging';
import { csrfProtection } from './session/csrf.middleware';
import { SessionController } from './session/session.controller';
import type { SessionRepository } from './session/session.repository';
import { SessionService } from './session/session.service';

export interface AppDependencies {
  redis: RedisPing;
  sessions: SessionRepository;
  now?: () => number;
  appOrigin: string;
  writeLog: WriteLog;
}

@Module({})
class AppModule {
  static register(
    deps: AppDependencies,
    sessions: SessionService,
    extraControllers: Type[],
  ): DynamicModule {
    return {
      module: AppModule,
      controllers: [HealthController, SessionController, ...extraControllers],
      providers: [
        { provide: REDIS, useValue: deps.redis },
        { provide: SessionService, useValue: sessions },
      ],
    };
  }
}

/** `extraControllers` lets tests mount probe handlers behind the same pipeline. */
export async function createApp(
  deps: AppDependencies,
  extraControllers: Type[] = [],
): Promise<NestExpressApplication> {
  const sessions = new SessionService(deps.sessions, deps.now);
  // Route exactly as the CSRF middleware compares paths. Express reads these once, when it
  // builds its router, and the ExpressAdapter constructor already does: set them first.
  const server = express();
  server.enable('case sensitive routing');
  server.enable('strict routing');
  const app = await NestFactory.create<NestExpressApplication>(
    AppModule.register(deps, sessions, extraControllers),
    new ExpressAdapter(server),
    { logger: false, bodyParser: false },
  );
  app.disable('x-powered-by');
  // The logger goes first so that requests rejected by the body parser are logged too.
  app.use(requestLogger(deps.writeLog));
  // Before the body parser: rejected requests are never parsed.
  app.use(csrfProtection({ appOrigin: deps.appOrigin, sessions, writeLog: deps.writeLog }));
  app.useBodyParser('json');
  app.useGlobalFilters(new GenericExceptionFilter());
  await app.init();
  return app;
}
