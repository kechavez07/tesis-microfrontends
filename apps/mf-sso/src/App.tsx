import { useEffect, useState } from 'react';
import { loginWithPassword, logout, readSessionState, verifyTotp } from './api';
import PasswordForm from './PasswordForm';
import { onSessionEnded } from './session';
import TotpForm from './TotpForm';

type Step = 'password' | 'face' | 'totp' | 'enrolment' | 'unsupported';

const TITLES: Record<Step, string> = {
  password: 'Iniciar sesión',
  face: 'Verificación por rostro',
  totp: 'Verificación en dos pasos',
  enrolment: 'Registro pendiente',
  unsupported: 'Primer ingreso',
};

const BAD_CREDENTIALS = 'Correo o contraseña incorrectos.';
const BAD_CODE = 'No se pudo verificar el código.';
const UNAVAILABLE = 'No se pudo completar el inicio de sesión. Inténtelo de nuevo.';
const LOGOUT_FAILED = 'No se pudo cerrar la sesión.';

const goTo = (url: string) => window.location.assign(url);

export default function App({ navigate = goTo }: { navigate?: (url: string) => void }) {
  const [step, setStep] = useState<Step>('password');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const show = (next: Step) => {
    setError(null);
    setStep(next);
  };

  // Only the enrolment screen holds a session; a presession has nothing to clear.
  useEffect(() => {
    if (step !== 'enrolment') return;
    return onSessionEnded(() => {
      setError(null);
      setStep('password');
    });
  }, [step]);

  async function signOut() {
    setBusy(true);
    setError(null);
    const result = await logout();
    setBusy(false);
    // A 401 means the session was already gone.
    if (result.ok || result.failure === 'rejected') show('password');
    else setError(LOGOUT_FAILED);
  }

  async function submitPassword(email: string, password: string) {
    setBusy(true);
    setError(null);
    const result = await loginWithPassword(email, password);
    setBusy(false);
    if (!result.ok) {
      setError(result.failure === 'rejected' ? BAD_CREDENTIALS : UNAVAILABLE);
    } else if (result.value === 'TOTP') {
      show('totp');
    } else if (result.value === 'FACE') {
      show('face');
    } else {
      show('unsupported');
    }
  }

  async function submitCode(code: string) {
    setBusy(true);
    setError(null);
    const verified = await verifyTotp(code);
    if (!verified.ok) {
      setBusy(false);
      setError(verified.failure === 'rejected' ? BAD_CODE : UNAVAILABLE);
      return;
    }
    // The 204 does not say whether the session is usable; only /bff/session does.
    const session = await readSessionState();
    setBusy(false);
    if (session.ok && session.value === 'ACTIVA') {
      navigate('/');
    } else if (session.ok && session.value === 'PENDIENTE_ENROLAMIENTO') {
      show('enrolment');
    } else {
      setError(UNAVAILABLE);
    }
  }

  return (
    <main>
      <h1>{TITLES[step]}</h1>
      {error && <p role="alert">{error}</p>}

      {step === 'password' && <PasswordForm busy={busy} onSubmit={submitPassword} />}

      {step === 'face' && (
        <>
          <p>La verificación por rostro todavía no está disponible.</p>
          <button type="button" onClick={() => show('totp')}>
            Usar código de autenticación
          </button>
        </>
      )}

      {step === 'totp' && <TotpForm busy={busy} onSubmit={submitCode} />}

      {step === 'enrolment' && (
        <>
          <p>Para continuar debe completar su registro. Esta opción todavía no está disponible.</p>
          <button type="button" disabled={busy} onClick={signOut}>
            Cerrar sesión
          </button>
        </>
      )}

      {step === 'unsupported' && (
        <p>Su cuenta requiere completar el primer ingreso, que todavía no está disponible.</p>
      )}

      {step !== 'password' && step !== 'enrolment' && (
        <button
          type="button"
          className="secondary"
          disabled={busy}
          onClick={() => show('password')}
        >
          Volver al inicio
        </button>
      )}
    </main>
  );
}
