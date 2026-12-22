import { useCallback, useEffect, useState } from 'react';
import { acceptConditions, type Conditions, readConditions } from './api';

const LOAD_FAILED = 'No se pudieron cargar las condiciones. Recargue la página.';
const ACCEPT_FAILED =
  'No se pudo registrar su aceptación. Revise las condiciones vigentes e inténtelo de nuevo.';

/** A 401 here publishes session:ended, which the parent handles. */
export default function ConditionsStep({ onAccepted }: { onAccepted: () => void }) {
  const [conditions, setConditions] = useState<Conditions | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const show = useCallback((result: Awaited<ReturnType<typeof readConditions>>) => {
    if (result.ok) setConditions(result.value);
    else setError(LOAD_FAILED);
  }, []);

  useEffect(() => {
    void readConditions().then(show);
  }, [show]);

  async function accept(version: string) {
    setBusy(true);
    setError(null);
    const result = await acceptConditions(version);
    if (result.ok) {
      onAccepted();
      return;
    }
    // A 400 means the version on screen is no longer in force: show the current one.
    if (result.failure === 'invalid') show(await readConditions());
    setError(ACCEPT_FAILED);
    setBusy(false);
  }

  return (
    <>
      {error && <p role="alert">{error}</p>}
      {conditions && (
        <>
          <p className="conditions">{conditions.texto}</p>
          <button type="button" disabled={busy} onClick={() => accept(conditions.version)}>
            Aceptar
          </button>
        </>
      )}
    </>
  );
}
