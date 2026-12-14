import { useEffect, useState } from 'react';
import {
  changePassword,
  confirmTotp,
  loginWithPassword,
  logout,
  type NextFactor,
  probeSession,
  readSessionState,
  setupTotp,
  verifyTotp,
} from './api';
import ChangePasswordForm from './ChangePasswordForm';
import ConditionsStep from './ConditionsStep';
import PasswordForm from './PasswordForm';
import { onSessionEnded } from './session';
import TotpForm from './TotpForm';
import TotpQr from './TotpQr';

type Step = 'password' | 'face' | 'totp' | 'change' | 'setup' | 'conditions' | 'registration';

const TITLES: Record<Step, string> = {
  password: 'Iniciar sesión',
  face: 'Verificación por rostro',
  totp: 'Verificación en dos pasos',
  change: 'Primer ingreso: cambie su contraseña',
  setup: 'Primer ingreso: active el segundo factor',
  conditions: 'Registro pendiente',
  registration: 'Registro pendiente',
};

const BAD_CREDENTIALS = 'Correo o contraseña incorrectos.';
const BAD_CODE = 'No se pudo verificar el código.';
const UNAVAILABLE = 'No se pudo completar el inicio de sesión. Inténtelo de nuevo.';
const LOGOUT_FAILED = 'No se pudo cerrar la sesión.';
const CHANGE_FAILED = 'No se pudo cambiar la contraseña.';
const POLICY =
  'La contraseña nueva debe tener entre 12 y 256 caracteres y ser distinta de la actual.';
const MISMATCH = 'Las contraseñas nuevas no coinciden.';

const goTo = (url: string) => window.location.assign(url);

export default function App({ navigate = goTo }: { navigate?: (url: string) => void }) {
  const [step, setStep] = useState<Step>('password');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Provisional TOTP secret: memory only, dropped as soon as the step is left.
  const [otpauthUri, setOtpauthUri] = useState<string | null>(null);
  const hasSession = step === 'conditions' || step === 'registration';

  const show = (next: Step) => {
    setError(null);
    setOtpauthUri(null);
    setStep(next);
  };

  // A reload with a pending session resumes the registration (FE-008).
  useEffect(() => {
    void probeSession().then((session) => {
      if (session.ok && session.value === 'PENDIENTE_ENROLAMIENTO') {
        setStep((current) => (current === 'password' ? 'conditions' : current));
      }
    });
  }, []);

  // Only the registration screens hold a session; a presession has nothing to clear.
  useEffect(() => {
    if (!hasSession) return;
    return onSessionEnded(() => {
      setError(null);
      setStep('password');
    });
  }, [hasSession]);

  async function follow(factor: NextFactor) {
    if (factor === 'TOTP') show('totp');
    else if (factor === 'FACE') show('face');
    else if (factor === 'CAMBIO_PASSWORD') show('change');
    else {
      // Requested here and not in an effect: a second call would replace the secret.
      show('setup');
      setBusy(true);
      const setup = await setupTotp();
      setBusy(false);
      if (setup.ok) setOtpauthUri(setup.value);
      else setError(UNAVAILABLE);
    }
  }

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
    if (result.ok) await follow(result.value);
    else setError(result.failure === 'rejected' ? BAD_CREDENTIALS : UNAVAILABLE);
  }

  async function submitNewPassword(current: string, next: string, repeated: string) {
    if (next !== repeated) {
      setError(MISMATCH);
      return;
    }
    setBusy(true);
    setError(null);
    const result = await changePassword(current, next);
    setBusy(false);
    if (result.ok) await follow(result.value);
    else if (result.failure === 'invalid') setError(POLICY);
    else setError(result.failure === 'rejected' ? CHANGE_FAILED : UNAVAILABLE);
  }

  async function submitCode(send: typeof verifyTotp, code: string) {
    setBusy(true);
    setError(null);
    const verified = await send(code);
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
      show('conditions');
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

      {step === 'totp' && (
        <TotpForm busy={busy} onSubmit={(code) => submitCode(verifyTotp, code)} />
      )}

      {step === 'change' && <ChangePasswordForm busy={busy} onSubmit={submitNewPassword} />}

      {step === 'setup' && otpauthUri && (
        <>
          <TotpQr uri={otpauthUri} />
          <TotpForm
            busy={busy}
            submitLabel="Activar"
            onSubmit={(code) => submitCode(confirmTotp, code)}
          />
        </>
      )}

      {step === 'conditions' && <ConditionsStep onAccepted={() => show('registration')} />}

      {step === 'registration' && (
        <p>Aceptó las condiciones. El registro del rostro todavía no está disponible.</p>
      )}

      {hasSession && (
        <button type="button" className="secondary" disabled={busy} onClick={signOut}>
          Cerrar sesión
        </button>
      )}

      {step !== 'password' && !hasSession && (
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
