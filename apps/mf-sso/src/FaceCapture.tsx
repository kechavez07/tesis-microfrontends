import { useEffect, useRef, useState } from 'react';
import type { Capture, Challenge, FaceFailure, FaceResult } from './api';
import { captureFrames, closeCamera, openCamera } from './camera';
import { createFaceGuide } from './faceGuide';

const NO_CAMERA = 'No se pudo acceder a la cámara. Revise el permiso del navegador.';
const UNAVAILABLE = 'No se pudo completar la captura. Inténtelo de nuevo.';
const HINT_INTERVAL_MS = 500;

/** Failures that end this step; the rest are shown here and can be retried. */
export type LeaveReason = 'totp' | 'expired' | 'forbidden';

type Props = {
  requestChallenge: () => Promise<FaceResult<Challenge>>;
  send: (capture: Capture) => Promise<FaceResult<null>>;
  rejectedMessage: string;
  /** True while the capture is being verified, when leaving is no longer possible. */
  onBusyChange: (busy: boolean) => void;
  onSuccess: () => Promise<void>;
  onLeave: (reason: LeaveReason) => void;
};

export default function FaceCapture({
  requestChallenge,
  send,
  rejectedMessage,
  onBusyChange,
  onSuccess,
  onLeave,
}: Props) {
  const video = useRef<HTMLVideoElement>(null);
  // False once the step is left: nothing captured after that may be sent.
  const alive = useRef(true);
  const camera = useRef<MediaStream | null>(null);
  const [ready, setReady] = useState(false);
  const [running, setRunning] = useState(false);
  const [instruction, setInstruction] = useState<string | null>(null);
  const [hint, setHint] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    alive.current = true;
    let cancelled = false;
    let stream: MediaStream | null = null;
    let playing = false;
    let timer: ReturnType<typeof setInterval> | undefined;
    openCamera()
      .then(async (opened) => {
        // Left while the permission prompt was open.
        if (cancelled) return closeCamera(opened);
        stream = opened;
        camera.current = opened;
        const element = video.current!;
        element.srcObject = opened;
        await element.play();
        if (cancelled) return;
        playing = true;
        setReady(true);
        // Guidance is optional: without it the capture still works, the server decides (R7).
        const guide = await createFaceGuide();
        if (!cancelled) timer = setInterval(() => setHint(guide.hint(element)), HINT_INTERVAL_MS);
      })
      .catch(() => {
        if (!cancelled && !playing) setError(NO_CAMERA);
      });
    return () => {
      cancelled = true;
      alive.current = false;
      clearInterval(timer);
      if (stream) closeCamera(stream);
    };
  }, []);

  function fail(failure: FaceFailure) {
    if (failure.kind === 'rejected') setError(rejectedMessage);
    else if (failure.kind === 'unavailable') setError(UNAVAILABLE);
    else if (failure.kind === 'locked') {
      const seconds = failure.retryAfter ? `${failure.retryAfter} segundos` : 'unos segundos';
      setError(`Demasiados intentos. Espere ${seconds} e inténtelo de nuevo.`);
    } else onLeave(failure.kind);
  }

  async function attempt() {
    const challenge = await requestChallenge();
    if (!alive.current) return;
    if (!challenge.ok) return fail(challenge.failure);
    setInstruction(challenge.value.instruccion);
    const frames = await captureFrames(video.current!, () => !alive.current);
    if (!alive.current) return;
    if (!frames) return setError(UNAVAILABLE);
    onBusyChange(true);
    const result = await send({ ...challenge.value, frames });
    // Release the images as soon as they are sent.
    frames.length = 0;
    if (result.ok) {
      // The capture is over: the camera goes off before anything else happens.
      closeCamera(camera.current!);
      setReady(false);
      await onSuccess();
    }
    onBusyChange(false);
    if (alive.current && !result.ok) fail(result.failure);
  }

  async function start() {
    setRunning(true);
    setError(null);
    await attempt();
    setInstruction(null);
    setRunning(false);
  }

  return (
    <>
      {error && <p role="alert">{error}</p>}
      <video ref={video} className="camera" muted playsInline aria-label="Vista de la cámara" />
      <p aria-live="polite" className="instruction">
        {instruction}
      </p>
      {hint && <p className="hint">{hint}</p>}
      {ready && (
        <button type="button" disabled={running} onClick={start}>
          Comenzar
        </button>
      )}
    </>
  );
}
