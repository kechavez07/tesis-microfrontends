import 'reflect-metadata';
import { type DynamicModule, Module } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import type { NestExpressApplication } from '@nestjs/platform-express';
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
  static register(deps: AppDependencies, sessions: SessionService): DynamicModule {
    return {
      module: AppModule,
      controllers: [HealthController, SessionController],
      providers: [
        { provide: REDIS, useValue: deps.redis },
        { provide: SessionService, useValue: sessions },
      ],
    };
  }
}

export async function createApp(deps: AppDependencies): Promise<NestExpressApplication> {
  const sessions = new SessionService(deps.sessions, deps.now);
  const app = await NestFactory.create<NestExpressApplication>(AppModule.register(deps, sessions), {
    logger: false,
    bodyParser: false,
  });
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
