// The beat clock, the virtual camera and the small animation helpers shared by every layer.
// All authored times are beats. timeline.py is the single source of truth; it exports timeline.generated.json.
import {spring} from 'remotion';
import timeline from './timeline.generated.json';

export const TL = timeline;
export const {fps: FPS, width: W, height: H, durationFrames: DURATION} = timeline;
export const B0 = timeline.beat0;                // film seconds of beat 0
export const BP = timeline.beatPeriod;           // film seconds per beat (one constant tempo)
export const CROP_W = timeline.cropW;            // content pixels of one source frame
export const CROP_H = timeline.cropH;
export const FIT = W / CROP_W;                   // scale of zoom 1
export const COVER = Math.max(W / CROP_W, H / CROP_H);   // smallest scale that fills the canvas

export const FONT = '"Microsoft YaHei", "SimHei", "Noto Sans SC", sans-serif';
export const FONT_EN = '"Segoe UI", "Arial", sans-serif';

export const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, t) => a + (b - a) * t;
/** Fast out of the start, settles into the end (camera moves and pop-ins). */
export const easeOut = (x) => { const t = clamp(x); return 1 - (1 - t) ** 3; };
export const smooth = (x) => { const t = clamp(x); return t * t * (3 - 2 * t); };

export const secAt = (k) => B0 + k * BP;
export const frameAt = (k) => Math.round(secAt(k) * FPS);
export const beatAt = (frame) => (frame / FPS - B0) / BP;
/** 0..1 progress of the current frame from beat k0 to k1. */
export const prog = (frame, k0, k1) => clamp((beatAt(frame) - k0) / (k1 - k0));

export const rnd = (seed) => { const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };

/** Spring pop that starts on beat k0 (1 = settled). */
export const pop = (frame, k0, config = {damping: 12, stiffness: 190, mass: 0.9}) =>
  spring({frame: frame - frameAt(k0), fps: FPS, config});

/** 1 at beat k0, decaying to 0 at beat k1 (impacts, flashes, shakes). */
export const decay = (frame, k0, k1) => { const b = beatAt(frame); return b < k0 ? 0 : clamp(1 - (b - k0) / (k1 - k0)); };

// ---------------------------------------------------------------- camera
// A camera is [cx, cy, z] in content pixels: (cx, cy) sits in the canvas centre at zoom z (1 = the width fits).
// It never shows beyond the frame: near an edge the centre slides inward.
export function cameraAt(shot, beat) {
  const keys = shot.cam;
  if (beat <= keys[0][0]) return keys[0].slice(1);
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i], b = keys[i + 1];
    if (beat <= b[0]) {
      const p = easeOut((beat - a[0]) / (b[0] - a[0]));
      return [1, 2, 3].map((j) => a[j] + (b[j] - a[j]) * p);
    }
  }
  return keys[keys.length - 1].slice(1);
}

export const camScale = ([cx, cy, z]) => Math.max(z, 1.0001) * FIT;

/** Where the source frame sits on the canvas under a camera: {left, top, s}. */
export function plateRect(cam) {
  const s = camScale(cam), w = CROP_W * s, h = CROP_H * s;
  return {left: clamp(W / 2 - cam[0] * s, W - w, 0), top: clamp(H / 2 - cam[1] * s, H - h, 0), s};
}

/** Canvas position of content point (x, y): things that must stick to the game picture go through this. */
export const project = (cam, x, y) => { const r = plateRect(cam); return [r.left + x * r.s, r.top + y * r.s]; };

export const plateStyle = (cam) => {
  const r = plateRect(cam);
  return {position: 'absolute', left: r.left, top: r.top, width: CROP_W * r.s, height: CROP_H * r.s};
};

/** Style of a content rectangle [x, y, w, h] on the canvas under a camera. */
export const rectStyle = (cam, [x, y, w, h]) => {
  const [l, t] = project(cam, x, y);
  return {left: l, top: t, width: w * plateRect(cam).s, height: h * plateRect(cam).s};
};

/** Big outlined text used by stamps and bursts. */
export const stampText = (size, color, stroke = '#111') => ({
  fontFamily: FONT, fontWeight: 900, fontSize: size, color,
  WebkitTextStroke: `${Math.max(3, size * 0.085)}px ${stroke}`, paintOrder: 'stroke fill',
  lineHeight: 1.1, whiteSpace: 'nowrap', letterSpacing: size * 0.04,
});
