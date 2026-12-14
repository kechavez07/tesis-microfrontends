// Loads a module from its manifest, failing closed (contracts/manifiesto.md).
import type { ManifiestoModulo } from '@tesis/shell-contract';
import { MODULES } from './registry';

export type ModuleName = 'academico' | 'biblioteca';

export type LoadResult = 'ready' | 'unavailable';

export interface ModuleLoader {
  load(name: ModuleName): Promise<LoadResult>;
}

export interface LoaderDeps {
  document: Document;
  elements: Pick<CustomElementRegistry, 'get' | 'whenDefined'>;
  fetch: typeof fetch;
}

const DEFINITION_TIMEOUT_MS = 10_000;
const INTEGRITY = /^sha384-[A-Za-z0-9+/]{64}$/;

/** Allow list: a hashed file directly under /mf/<name>/, on this origin. */
function isValidEntry(name: ModuleName, entry: string) {
  const allowed = new RegExp(`^/mf/${name}/[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]{8,}\\.js$`);
  if (!allowed.test(entry)) return false;
  const url = new URL(entry, location.origin);
  return url.origin === location.origin && url.pathname === entry;
}

function isValidManifest(name: ModuleName, body: unknown): body is ManifiestoModulo {
  if (typeof body !== 'object' || body === null) return false;
  const { nombre, elemento, entry, integrity } = body as Record<string, unknown>;
  return (
    nombre === name &&
    elemento === MODULES[name].elemento &&
    typeof entry === 'string' &&
    isValidEntry(name, entry) &&
    typeof integrity === 'string' &&
    INTEGRITY.test(integrity)
  );
}

export function createModuleLoader({ document, elements, fetch }: LoaderDeps): ModuleLoader {
  // One attempt per document: a failed module is not retried until the page is reloaded.
  const loads = new Map<ModuleName, Promise<LoadResult>>();

  function insert({ elemento, entry, integrity }: ManifiestoModulo) {
    return new Promise<LoadResult>((resolve) => {
      const script = document.createElement('script');
      script.type = 'module';
      script.setAttribute('src', entry);
      script.setAttribute('integrity', integrity);

      const timer = setTimeout(() => resolve('unavailable'), DEFINITION_TIMEOUT_MS);
      const settle = (result: LoadResult) => {
        clearTimeout(timer);
        resolve(result);
      };
      script.addEventListener('error', () => settle('unavailable'));
      void elements.whenDefined(elemento).then(() => settle('ready'));
      document.head.append(script);
    });
  }

  async function run(name: ModuleName): Promise<LoadResult> {
    try {
      const response = await fetch(`/mf/${name}/manifest.json`, { cache: 'no-cache' });
      if (response.status !== 200) return 'unavailable';
      const manifest: unknown = await response.json();
      if (!isValidManifest(name, manifest)) return 'unavailable';
      // Somebody else defined the element: never mount code the shell did not load.
      if (elements.get(manifest.elemento)) return 'unavailable';
      return await insert(manifest);
    } catch {
      return 'unavailable';
    }
  }

  return {
    load(name) {
      let load = loads.get(name);
      if (!load) {
        load = run(name);
        loads.set(name, load);
      }
      return load;
    },
  };
}
