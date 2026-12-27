import 'reflect-metadata';
import { type DynamicModule, Module, type Type } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { ExpressAdapter, type NestExpressApplication } from '@nestjs/platform-express';
import express from 'express';
import { AssertionVerifier } from './auth/assertion.verifier';
import { AuthController } from './auth/auth.controller';
import { FirstLoginController } from './auth/first-login.controller';
import { AuthSvcClient } from './auth/auth-svc.client';
import { FaceController } from './auth/face.controller';
import { FACE_ENROLL_PATH, FACE_VERIFY_PATH, MAX_CAPTURE_BYTES } from './auth/face-capture';
import { requireFacePresession } from './auth/face-presession.guard';
import type { LoginDependencies } from './auth/login.dependencies';
import { LOGIN_RUNTIME, type LoginRuntime } from './auth/login.steps';
import { GenericExceptionFilter } from './errors';
import {
  GRAPHQL_RUNTIME,
  GraphqlController,
  type GraphqlDependencies,
  type GraphqlRuntime,
} from './graphql/graphql.controller';
import { createOperationValidator } from './graphql/operation.validator';
import { HealthController, REDIS, type RedisPing } from './health.controller';
import { requestLogger, type WriteLog } from './logging';
import { csrfProtection } from './session/csrf.middleware';
import { pendingEnrolmentGate } from './session/pending-enrolment.gate';
import { SessionController } from './session/session.controller';
import type { SessionRepository } from './session/session.repository';
import { SessionService } from './session/session.service';
import { INTERNAL_LOG, InternalController } from './tokens/internal.controller';
import { InternalTokenIssuer } from './tokens/internal-token.issuer';
import { JwksController } from './tokens/jwks.controller';

export interface AppDependencies {
  redis: RedisPing;
  sessions: SessionRepository;
  now?: () => number;
  appOrigin: string;
  writeLog: WriteLog;
  /** Mounts `/bff/auth/{password,totp,logout}` when present. */
  login?: LoginDependencies;
  /** Mounts `/graphql/<module>` when present; needs `login`, which holds the signing key. */
  graphql?: GraphqlDependencies;
}

@Module({})
class AppModule {
  static register(
    deps: AppDependencies,
    sessions: SessionService,
    extraControllers: Type[],
    login?: LoginRuntime,
    graphql?: GraphqlRuntime,
  ): DynamicModule {
    return {
      module: AppModule,
      controllers: [
        HealthController,
        SessionController,
        ...(login
          ? [
              AuthController,
              FirstLoginController,
              FaceController,
              JwksController,
              InternalController,
            ]
          : []),
        ...(graphql ? [GraphqlController] : []),
        ...extraControllers,
      ],
      providers: [
        { provide: REDIS, useValue: deps.redis },
        { provide: SessionService, useValue: sessions },
        ...(login
          ? [
              { provide: LOGIN_RUNTIME, useValue: login },
              { provide: InternalTokenIssuer, useValue: login.issuer },
              { provide: INTERNAL_LOG, useValue: login.writeLog },
            ]
          : []),
        ...(graphql ? [{ provide: GRAPHQL_RUNTIME, useValue: graphql }] : []),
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
  const now = deps.now ?? Date.now;
  const { login } = deps;
  // Express believes X-Forwarded-For only from these peers; with none, `req.ip` is the socket.
  server.set(
    'trust proxy',
    login && login.trustedProxies.length > 0 ? login.trustedProxies : false,
  );
  const runtime: LoginRuntime | undefined = login && {
    client: new AuthSvcClient(login.authSvcUrl),
    issuer: new InternalTokenIssuer(login.internalSigningKey, now),
    verifier: new AssertionVerifier(login.assertionPublicKey, login.assertionReplay, now),
    writeLog: deps.writeLog,
  };
  const graphql: GraphqlRuntime | undefined = deps.graphql &&
    runtime && {
      services: deps.graphql.services,
      isValid: createOperationValidator(deps.graphql.introspection),
      issuer: runtime.issuer,
      writeLog: deps.writeLog,
    };
  const app = await NestFactory.create<NestExpressApplication>(
    AppModule.register(deps, sessions, extraControllers, runtime, graphql),
    new ExpressAdapter(server),
    { logger: false, bodyParser: false },
  );
  app.disable('x-powered-by');
  // The logger goes first so that requests rejected by the body parser are logged too.
  app.use(requestLogger(deps.writeLog));
  // Before the CSRF check, so a pending session never counts as active: fail closed (SES-016).
  app.use(pendingEnrolmentGate({ appOrigin: deps.appOrigin, sessions, writeLog: deps.writeLog }));
  // Before the body parser: rejected requests are never parsed.
  app.use(csrfProtection({ appOrigin: deps.appOrigin, sessions, writeLog: deps.writeLog }));
  app.useBodyParser('json');
  // R6, R8: captures are buffered in memory, only on their two routes.
  if (runtime) {
    // `post` matches the exact path. The presession check comes before anything is read.
    const readCapture = express.raw({ type: 'multipart/form-data', limit: MAX_CAPTURE_BYTES });
    server.post(FACE_VERIFY_PATH, requireFacePresession(sessions, deps.writeLog), readCapture);
    server.post(FACE_ENROLL_PATH, readCapture);
  }
  app.useGlobalFilters(new GenericExceptionFilter());
  await app.init();
  return app;
}
