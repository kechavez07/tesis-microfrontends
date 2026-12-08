import 'reflect-metadata';
import { type DynamicModule, Module } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import type { NestExpressApplication } from '@nestjs/platform-express';
import { GenericExceptionFilter } from './errors';
import { HealthController, REDIS, type RedisPing } from './health.controller';
import { requestLogger, type WriteLog } from './logging';

export interface AppDependencies {
  redis: RedisPing;
  writeLog: WriteLog;
}

@Module({})
class AppModule {
  static register(deps: AppDependencies): DynamicModule {
    return {
      module: AppModule,
      controllers: [HealthController],
      providers: [{ provide: REDIS, useValue: deps.redis }],
    };
  }
}

export async function createApp(deps: AppDependencies): Promise<NestExpressApplication> {
  const app = await NestFactory.create<NestExpressApplication>(AppModule.register(deps), {
    logger: false,
    bodyParser: false,
  });
  app.disable('x-powered-by');
  // The logger goes first so that requests rejected by the body parser are logged too.
  app.use(requestLogger(deps.writeLog));
  app.useBodyParser('json');
  app.useGlobalFilters(new GenericExceptionFilter());
  await app.init();
  return app;
}
