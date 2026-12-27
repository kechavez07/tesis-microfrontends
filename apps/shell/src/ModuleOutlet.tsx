import { useEffect, useRef, useState } from 'react';
import type { ModuleLoader } from './loader';
import type { ElementModule } from './registry';

interface ModuleOutletProps {
  module: ElementModule;
  loader: ModuleLoader;
}

/** Mounts a new element on every visit and removes it on leave (FE-017). */
export default function ModuleOutlet({ module, loader }: ModuleOutletProps) {
  const host = useRef<HTMLDivElement>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let left = false;
    let element: HTMLElement | undefined;
    void loader.load(module.nombre).then((result) => {
      if (left) return;
      if (result === 'unavailable') {
        setUnavailable(true);
        return;
      }
      element = document.createElement(module.elemento);
      host.current?.append(element);
    });
    return () => {
      left = true;
      element?.remove();
    };
  }, [module, loader]);

  return unavailable ? <p role="alert">Módulo no disponible</p> : <div ref={host} />;
}
