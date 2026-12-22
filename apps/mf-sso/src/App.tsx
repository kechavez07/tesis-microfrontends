import { useEffect, useState } from 'react';
import {
  changePassword,
  confirmTotp,
  enrollChallenge,
  enrollFace,
  loginChallenge,
  loginWithPassword,
  logout,
  type NextFactor,
  probeSession,
  readSessionState,
  setupTotp,
  verifyFace,
  verifyTotp,
} from './api';
import ChangePasswordForm from './ChangePasswordForm';
import ConditionsStep from './ConditionsStep';
import FaceCapture, { type LeaveReason } from './FaceCapture';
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
const NOT_VERIFIED = 'Verificación no superada.';
const NOT_ENROLLED = 'No se pudo registrar el rostro.';
const USE_TOTP = 'Use su código de autenticación para continuar.';
const SIGN_IN_AGAIN = 'La verificación caducó. Inicie sesión de nuevo.';

const goTo = (url: string) => window.location.assign(url);

export default function App({ navigate = goTo }: { navigate?: (url: string) => void }) {
  const [step, setStep] = useState<Step>('password');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // The factor passed but /bff/session could not be read: offer to read it again.
  const [sessionUnread, setSessionUnread] = useState(false);
  // Provisional TOTP secret: memory only, dropped as soon as the step is left.
  const [otpauthUri, setOtpauthUri] = useState<string | null>(null);
  const hasSession = step === 'conditions' || step === 'registration';

  const show = (next: Step) => {
    setError(null);
    setOtpauthUri(null);
    setSessionUnread(false);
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
    await enterSession();
    setBusy(false);
  }

  /** A 204 or 201 does not say whether the session is usable; only /bff/session does. */
  async function enterSession() {
    setError(null);
    const session = await readSessionState();
    setSessionUnread(!session.ok);
    if (session.ok && session.value === 'ACTIVA') {
      navigate('/');
    } else if (session.ok && session.value === 'PENDIENTE_ENROLAMIENTO') {
      show('conditions');
    } else {
      setError(UNAVAILABLE);
    }
  }

  function leaveLoginFace(reason: LeaveReason) {
    show(reason === 'expired' ? 'password' : 'totp');
    setError(reason === 'expired' ? SIGN_IN_AGAIN : USE_TOTP);
  }

  // An expired session is handled by session:ended.
  function leaveEnrolment(reason: LeaveReason) {
    if (reason !== 'expired') setError(UNAVAILABLE);
  }

  return (
    <main>
      <h1>{TITLES[step]}</h1>
      {error && <p role="alert">{error}</p>}

      {sessionUnread && (
        <button type="button" onClick={enterSession}>
          Reintentar
        </button>
      )}

      {step === 'password' && <PasswordForm busy={busy} onSubmit={submitPassword} />}

      {step === 'face' && (
        <>
          <FaceCapture
            requestChallenge={loginChallenge}
            send={verifyFace}
            rejectedMessage={NOT_VERIFIED}
            onBusyChange={setBusy}
            onSuccess={enterSession}
            onLeave={leaveLoginFace}
          />
          <button type="button" className="secondary" disabled={busy} onClick={() => show('totp')}>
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
        <>
          <p>Registro del rostro: mire a la cámara y siga la instrucción.</p>
          <FaceCapture
            requestChallenge={enrollChallenge}
            send={enrollFace}
            rejectedMessage={NOT_ENROLLED}
            onBusyChange={setBusy}
            onSuccess={enterSession}
            onLeave={leaveEnrolment}
          />
        </>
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
