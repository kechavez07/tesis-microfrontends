// MediaPipe only guides the user (R7): it never decides liveness, gesture or identity.
// Everything is loaded from this origin, pinned and checked with SRI (FE-007, R15).
import { type Detection, FaceDetector } from '@mediapipe/tasks-vision';
import assets from '../mediapipe.lock.json';

export type FaceGuide = { hint: (video: HTMLVideoElement) => string };

const url = (name: keyof typeof assets.files) =>
  `${import.meta.env.BASE_URL}mediapipe/${assets.version}/${name}`;

async function verified(name: keyof typeof assets.files) {
  const response = await fetch(url(name), { integrity: assets.files[name] });
  if (!response.ok) throw new Error('MediaPipe asset unavailable');
  return response.arrayBuffer();
}

function loadScript(name: keyof typeof assets.files) {
  return new Promise<void>((resolve, reject) => {
    const script = document.createElement('script');
    script.src = url(name);
    script.integrity = assets.files[name];
    script.addEventListener('load', () => resolve());
    script.addEventListener('error', () => reject(new Error('MediaPipe loader rejected')));
    document.head.appendChild(script);
  });
}

export function framingHint(detections: Pick<Detection, 'boundingBox'>[], width: number) {
  const box = detections[0]?.boundingBox;
  if (!box) return 'No se ve su rostro.';
  if (detections.length > 1) return 'Debe aparecer una sola persona.';
  if (box.width < width * 0.25) return 'Acérquese a la cámara.';
  if (box.width > width * 0.7) return 'Aléjese un poco.';
  if (Math.abs(box.originX + box.width / 2 - width / 2) > width * 0.2) return 'Centre su rostro.';
  return 'Rostro bien encuadrado.';
}

async function load(): Promise<FaceGuide> {
  const [wasmBinary, model] = await Promise.all([
    verified('vision_wasm_internal.wasm'),
    verified('blaze_face_short_range.tflite'),
    loadScript('vision_wasm_internal.js'),
  ]);
  // Emscripten takes these bytes instead of fetching the WASM again without integrity.
  Object.assign(globalThis, { Module: { wasmBinary } });
  const detector = await FaceDetector.createFromOptions(
    // Empty loader path: the script is already on the page, loaded with its integrity.
    { wasmLoaderPath: '', wasmBinaryPath: url('vision_wasm_internal.wasm') },
    { baseOptions: { modelAssetBuffer: new Uint8Array(model) }, runningMode: 'VIDEO' },
  );
  return {
    hint: (video) =>
      framingHint(detector.detectForVideo(video, performance.now()).detections, video.videoWidth),
  };
}

let guide: Promise<FaceGuide> | null = null;

/** Loaded once per document; a failed load can be retried. */
export function createFaceGuide() {
  guide ??= load().catch((error: unknown) => {
    guide = null;
    throw error;
  });
  return guide;
}
