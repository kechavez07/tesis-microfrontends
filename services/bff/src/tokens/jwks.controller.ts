import { Controller, Get, Inject } from '@nestjs/common';
import { InternalTokenIssuer, type PublicJwk } from './internal-token.issuer';

/**
 * Internal network only (contracts/token-interno): the path stays outside `/bff/*`, and
 * `edge-proxy` answers 404 to `/internal/*`.
 */
@Controller('internal')
export class JwksController {
  constructor(@Inject(InternalTokenIssuer) private readonly issuer: InternalTokenIssuer) {}

  @Get('jwks.json')
  async jwks(): Promise<{ keys: PublicJwk[] }> {
    return { keys: [await this.issuer.publicJwk()] };
  }
}
