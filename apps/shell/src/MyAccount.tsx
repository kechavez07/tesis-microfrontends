import { useEffect, useRef, useState } from 'react';

interface MyAccountProps {
  /** Resolves once the consent is revoked; rejects if nothing was revoked. */
  onRevoke: () => Promise<void>;
}

/** "Mi cuenta": revocation of the biometric consent, always behind a confirmation (BIO-018). */
export default function MyAccount({ onRevoke }: MyAccountProps) {
  const [step, setStep] = useState<'idle' | 'confirming' | 'revoking'>('idle');
  const [failed, setFailed] = useState(false);
  const confirmation = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const cancelled = useRef(false);

  // Keyboard and screen reader users follow the step that just appeared.
  useEffect(() => {
    if (step === 'confirming') confirmation.current?.focus();
    if (step === 'idle' && cancelled.current) trigger.current?.focus();
  }, [step]);

  function revoke() {
    setStep('revoking');
    setFailed(false);
    void onRevoke().catch(() => {
      setFailed(true);
      setStep('confirming');
    });
  }

  return (
    <>
      <h1>Mi cuenta</h1>
      <h2>Consentimiento biométrico</h2>
      <p>Si lo revoca, se elimina su registro facial.</p>
      {step === 'idle' ? (
        <button ref={trigger} type="button" onClick={() => setStep('confirming')}>
          Revocar consentimiento
        </button>
      ) : (
        <div ref={confirmation} role="group" aria-labelledby="revoke-title" tabIndex={-1}>
          <h3 id="revoke-title">¿Revocar el consentimiento?</h3>
          <p>
            Se cerrarán todas sus sesiones, en este y en otros dispositivos, y en su siguiente
            ingreso deberá registrar su rostro de nuevo.
          </p>
          <button type="button" disabled={step === 'revoking'} onClick={revoke}>
            Confirmar revocación
          </button>
          <button
            type="button"
            disabled={step === 'revoking'}
            onClick={() => {
              cancelled.current = true;
              setFailed(false);
              setStep('idle');
            }}
          >
            Cancelar
          </button>
        </div>
      )}
      {failed && <p role="alert">No se pudo revocar el consentimiento. Inténtelo de nuevo.</p>}
    </>
  );
}
