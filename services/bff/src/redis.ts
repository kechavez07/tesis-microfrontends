import { Redis } from 'ioredis';
import type { Config } from './config';

/** Commands fail fast while Redis is unreachable, so requests never hang on it. */
export function createRedis({ host, port, password }: Config['redis']): Redis {
  const redis = new Redis({
    host,
    port,
    password,
    enableOfflineQueue: false,
    maxRetriesPerRequest: 1,
    commandTimeout: 2000,
  });
  // Without a listener ioredis prints raw errors, including the host (R11, R14).
  redis.on('error', () => undefined);
  return redis;
}
