import { Controller, Get, Inject, Res } from '@nestjs/common';
import type { Response } from 'express';

export const REDIS = Symbol('redis');

export interface RedisPing {
  ping(): Promise<string>;
}

@Controller('health')
export class HealthController {
  constructor(@Inject(REDIS) private readonly redis: RedisPing) {}

  @Get()
  async check(@Res() response: Response): Promise<void> {
    try {
      await this.redis.ping();
      response.status(200).json({ status: 'ok' });
    } catch {
      response.status(503).json({ status: 'error' });
    }
  }
}
