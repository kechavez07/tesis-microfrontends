'use client';

import { useEffect } from 'react';

// /sso is another document outside this zone's basePath, so next/navigation cannot reach it.
export function GoToSso() {
  useEffect(() => {
    // /sso is another app, outside this zone's basePath.
    window.location.replace('/sso');
  }, []);
  return (
    <p>
      <a href="/sso">Ir al inicio de sesión</a>
    </p>
  );
}
