// Camera and frame capture. Frames live in memory only and are never stored or logged (R8).
export const FRAME_COUNT = 15;
const FRAME_INTERVAL_MS = 300;
/** Time to read the instruction; the first frame stays neutral. */
const PREPARE_MS = 1500;
const MAX_WIDTH = 640;

export function openCamera() {
  // `mediaDevices` only exists in a secure context.
  if (!navigator.mediaDevices) return Promise.reject(new Error('camera unavailable'));
  return navigator.mediaDevices.getUserMedia({
    audio: false,
    video: { facingMode: 'user', width: { ideal: MAX_WIDTH }, height: { ideal: 480 } },
  });
}

export function closeCamera(stream: MediaStream) {
  for (const track of stream.getTracks()) track.stop();
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Returns `null` if `cancelled` turns true or the browser cannot encode a frame. */
export async function captureFrames(video: HTMLVideoElement, cancelled: () => boolean) {
  const scale = Math.min(1, MAX_WIDTH / video.videoWidth);
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(video.videoWidth * scale);
  canvas.height = Math.round(video.videoHeight * scale);
  const context = canvas.getContext('2d');
  if (!context || !canvas.width) return null;
  const frames: Blob[] = [];
  await wait(PREPARE_MS);
  while (frames.length < FRAME_COUNT) {
    if (cancelled()) return null;
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const frame = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, 'image/jpeg', 0.85),
    );
    if (!frame) return null;
    frames.push(frame);
    await wait(FRAME_INTERVAL_MS);
  }
  return cancelled() ? null : frames;
}
