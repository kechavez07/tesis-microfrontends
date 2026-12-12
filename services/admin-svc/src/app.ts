import 'reflect-metadata';
import { type DynamicModule, Module } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import type { NestExpressApplication } from '@nestjs/platform-express';
import type { DatabasePing } from './database';
import { GenericExceptionFilter } from './errors';
import { DATABASE, HealthController } from './health.controller';
import { requestLogger, type WriteLog } from './logging';

export interface AppDependencies {
  database: DatabasePing;
  writeLog: WriteLog;
}

@Module({})
class AppModule {
  static register(deps: AppDependencies): DynamicModule {
    return {
      module: AppModule,
      controllers: [HealthController],
      providers: [{ provide: DATABASE, useValue: deps.database }],
    };
  }
}

export async function createApp(deps: AppDependencies): Promise<NestExpressApplication> {
  const app = await NestFactory.create<NestExpressApplication>(AppModule.register(deps), {
    logger: false,
    // No route reads a body yet.
    bodyParser: false,
  });
  app.disable('x-powered-by');
  app.use(requestLogger(deps.writeLog));
  app.useGlobalFilters(new GenericExceptionFilter());
  await app.init();
  return app;
}
