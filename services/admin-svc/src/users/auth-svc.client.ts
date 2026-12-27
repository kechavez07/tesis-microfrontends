import { DomainError, type ErrorCode } from '../graphql/catalog';
import { type InternalRequest, isRecord, readJson, send, UpstreamError } from './internal-http';

export interface Usuario {
  id: string;
  email: string;
  nombreCompleto: string;
  rol: string;
  estado: string;
  creadoEn: string;
}

export interface NuevoUsuario {
  email: string;
  nombreCompleto: string;
  rol: string;
}

/** Expected refusals; anything else is an internal error. */
const REFUSALS: Record<number, ErrorCode> = {
  400: 'BAD_USER_INPUT',
  404: 'NOT_FOUND',
  409: 'EMAIL_EN_USO',
};

function object(value: unknown): Record<string, unknown> {
  if (!isRecord(value)) {
    throw new UpstreamError('auth-svc answered an unexpected shape');
  }
  return value;
}

function text(source: Record<string, unknown>, key: string): string {
  const value = source[key];
  if (typeof value !== 'string') {
    throw new UpstreamError(`auth-svc answered without ${key}`);
  }
  return value;
}

/** Copies the listed fields one by one, so nothing else can reach the client (ADM-001). */
function usuario(value: unknown): Usuario {
  const source = object(value);
  return {
    id: text(source, 'id'),
    email: text(source, 'email'),
    nombreCompleto: text(source, 'nombre_completo'),
    rol: text(source, 'rol'),
    estado: text(source, 'estado'),
    creadoEn: text(source, 'creado_en'),
  };
}

/** `/admin/usuarios*` of contracts/openapi/auth-svc.yaml. Users live there, never here (D12). */
export class AuthSvcClient {
  constructor(private readonly baseUrl: string) {}

  private async call(
    path: string,
    expected: number,
    request: InternalRequest,
  ): Promise<Record<string, unknown>> {
    const response = await send(this.baseUrl, path, request);
    if (response.status !== expected) {
      const code = REFUSALS[response.status];
      if (code) {
        throw new DomainError(code);
      }
      throw new UpstreamError(`auth-svc answered ${response.status}`);
    }
    return object(await readJson(response));
  }

  async list(token: string, requestId: string, limite: number, desplazamiento: number) {
    const query = new URLSearchParams({
      limite: String(limite),
      desplazamiento: String(desplazamiento),
    });
    const body = await this.call(`/admin/usuarios?${query}`, 200, {
      method: 'GET',
      token,
      requestId,
    });
    if (!Array.isArray(body.elementos) || typeof body.total !== 'number') {
      throw new UpstreamError('auth-svc answered an unexpected page');
    }
    return { elementos: body.elementos.map(usuario), total: body.total };
  }

  async create(token: string, requestId: string, entrada: NuevoUsuario) {
    const body = await this.call('/admin/usuarios', 201, {
      method: 'POST',
      token,
      requestId,
      body: {
        email: entrada.email,
        nombre_completo: entrada.nombreCompleto,
        rol: entrada.rol,
      },
    });
    return {
      usuario: usuario(body.usuario),
      passwordTemporal: text(body, 'password_temporal'),
    };
  }

  async changeRole(token: string, requestId: string, userId: string, rol: string) {
    const body = await this.call(`/admin/usuarios/${userId}/rol`, 200, {
      method: 'PUT',
      token,
      requestId,
      body: { rol },
    });
    return { usuario: usuario(body.usuario), rolCambiado: body.rol_cambiado === true };
  }

  async deactivate(token: string, requestId: string, userId: string): Promise<Usuario> {
    return usuario(
      await this.call(`/admin/usuarios/${userId}/desactivacion`, 200, {
        method: 'POST',
        token,
        requestId,
      }),
    );
  }
}
