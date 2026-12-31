import { FilesetResolver, HandLandmarker } from '@mediapipe/tasks-vision';
import { APP_CONFIG } from '../config';
import type { TrackedHand } from '../types/game';

/** MediaPipe hand skeleton connection pairs for landmark visualization. */
export const HAND_CONNECTIONS: ReadonlyArray<readonly [number, number]> = [
  [0, 1], [1, 2], [2, 3], [3, 4],       // thumb
  [0, 5], [5, 6], [6, 7], [7, 8],       // index
  [5, 9], [9, 10], [10, 11], [11, 12],  // middle
  [9, 13], [13, 14], [14, 15], [15, 16],// ring
  [13, 17], [17, 18], [18, 19], [19, 20], // pinky
  [0, 17],
];

export interface TrackerOptions {
  numHands?: number;
  minDetectionConfidence?: number;
  minPresenceConfidence?: number;
  minTrackingConfidence?: number;
}

/**
 * Browser-local MediaPipe HandLandmarker wrapper.
 * Webcam frames stay strictly in the browser and are never transmitted over the network.
 */
export class BrowserHandTracker {
  private landmarker: HandLandmarker | null = null;
  private lastVideoTime = -1;

  async init(options: TrackerOptions = {}): Promise<void> {
    if (this.landmarker) return;
    const vision = await FilesetResolver.forVisionTasks(APP_CONFIG.mediapipeWasmCdn);
    this.landmarker = await HandLandmarker.createFromOptions(vision, {
      baseOptions: {
        modelAssetPath: APP_CONFIG.handModelUrl,
        delegate: 'GPU',
      },
      runningMode: 'VIDEO',
      numHands: options.numHands ?? 2,
      minHandDetectionConfidence: options.minDetectionConfidence ?? 0.6,
      minHandPresenceConfidence: options.minPresenceConfidence ?? 0.6,
      minTrackingConfidence: options.minTrackingConfidence ?? 0.6,
    });
  }

  detect(video: HTMLVideoElement, timestampMs: number): TrackedHand[] | null {
    if (!this.landmarker || video.readyState < 2) return null;
    if (video.currentTime === this.lastVideoTime) return null;
    this.lastVideoTime = video.currentTime;

    const result = this.landmarker.detectForVideo(video, timestampMs);
    if (!result.landmarks || result.landmarks.length === 0) return [];

    const hands: TrackedHand[] = [];
    for (let i = 0; i < result.landmarks.length; i++) {
      const cat = result.handednesses?.[i]?.[0];
      const rawSide = cat?.categoryName === 'Left' ? 'Left' : 'Right';
      hands.push({
        handedness: rawSide,
        score: cat?.score ?? 0.8,
        landmarks: result.landmarks[i].map((p) => ({ x: p.x, y: p.y, z: p.z })),
      });
    }
    return hands;
  }

  dispose(): void {
    this.landmarker?.close();
    this.landmarker = null;
    this.lastVideoTime = -1;
  }
}

export async function startWebcamStream(): Promise<MediaStream> {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error('Webcam API is unavailable in this browser. Use HTTPS or localhost.');
  }
  return navigator.mediaDevices.getUserMedia({
    video: {
      width: { ideal: 640 },
      height: { ideal: 480 },
      facingMode: 'user',
    },
    audio: false,
  });
}

export function drawHandSkeleton(
  ctx: CanvasRenderingContext2D,
  hands: TrackedHand[],
  width: number,
  height: number,
  mirror = true,
): void {
  ctx.clearRect(0, 0, width, height);
  for (const hand of hands) {
    const color = hand.handedness === 'Left' ? '#22d3ee' : '#e879f9';
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    for (const [a, b] of HAND_CONNECTIONS) {
      const pa = hand.landmarks[a];
      const pb = hand.landmarks[b];
      const ax = (mirror ? 1 - pa.x : pa.x) * width;
      const ay = pa.y * height;
      const bx = (mirror ? 1 - pb.x : pb.x) * width;
      const by = pb.y * height;
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
    }
    ctx.stroke();

    for (let i = 0; i < hand.landmarks.length; i++) {
      const p = hand.landmarks[i];
      const px = (mirror ? 1 - p.x : p.x) * width;
      const py = p.y * height;
      ctx.fillStyle = i === 0 || i === 4 || i === 8 || i === 12 || i === 16 || i === 20 ? '#ffffff' : color;
      ctx.beginPath();
      ctx.arc(px, py, i === 0 ? 5 : 3.2, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}
