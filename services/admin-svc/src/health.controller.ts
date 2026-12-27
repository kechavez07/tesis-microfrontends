import { Controller, Get, Inject, Res } from '@nestjs/common';
import type { Response } from 'express';
import type { DatabasePing } from './database';

export const DATABASE = Symbol('database');

@Controller('health')
export class HealthController {
  constructor(@Inject(DATABASE) private readonly database: DatabasePing) {}

  @Get()
  async check(@Res() response: Response): Promise<void> {
    try {
      await this.database.ping();
      response.status(200).json({ status: 'ok' });
    } catch {
      response.status(503).json({ status: 'error' });
    }
  }
}
