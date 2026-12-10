// CI provides a disposable Redis through REDIS_URL; there is no default on purpose.
export function redisSettings() {
  if (!process.env.REDIS_URL) {
    throw new Error('REDIS_URL is required for integration tests');
  }
  const url = new URL(process.env.REDIS_URL);
  return { host: url.hostname, port: Number(url.port), password: url.password };
}
