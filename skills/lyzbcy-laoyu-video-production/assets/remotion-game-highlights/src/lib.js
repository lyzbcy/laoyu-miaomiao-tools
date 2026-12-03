// Beat clock, virtual camera and small animation helpers shared by every scene.
// All authored times are beats; the exported timeline (tpl/timeline.py) is the single source of truth.
import {Easing, interpolate, spring} from 'remotion';
import timeline from './timeline.generated.json';

export const TL = timeline;
export const {fps: FPS, width: W, height: H, durationFrames} = timeline;
export const CROP_W = timeline.fit.cropW;            // content pixels of one source frame
export const CROP_H = timeline.fit.cropH;
export const FIT = W / CROP_W;                       // zoom 1 = the whole frame inside the canvas
const beatsOut = timeline.beatsOut;                 // output seconds of integer beats

export const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, t) => a + (b - a) * t;

/** Output seconds of (fractional) beat k. */
export function secAt(k) {
  const i = Math.min(Math.floor(k), beatsOut.length - 2);
  return lerp(beatsOut[i], beatsOut[i + 1], k - i);
}
export const frameAt = (k) => Math.round(secAt(k) * FPS);

/** Beat at an output frame. */
export function beatAt(frame) {
  const t = frame / FPS;
  let lo = 0, hi = beatsOut.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (beatsOut[mid] <= t) lo = mid; else hi = mid;
  }
  return lo + (t - beatsOut[lo]) / (beatsOut[hi] - beatsOut[lo]);
}

/** 0..1 progress of the current frame between two beats (clamped). */
export const prog = (frame, k0, k1) => clamp((beatAt(frame) - k0) / (k1 - k0));

/** Keyframed value: keys = [[beat, value], ...], eased between keys. */
export function keyed(frame, keys, ease = Easing.inOut(Easing.cubic)) {
  if (frame <= 0) return keys[0][1];
  const b = beatAt(frame);
  if (b <= keys[0][0]) return keys[0][1];
  for (let i = 0; i < keys.length - 1; i++) {
    const [b0, v0] = keys[i], [b1, v1] = keys[i + 1];
    if (b <= b1) return lerp(v0, v1, ease((b - b0) / (b1 - b0)));
  }
  return keys[keys.length - 1][1];
}

/** Spring pop that starts at beat k0 (1 = settled). */
export const pop = (frame, k0, config = {damping: 12, stiffness: 190, mass: 0.9}) =>
  spring({frame: frame - frameAt(k0), fps: FPS, config});

/** [scale, rotate] of a quick punch on every beat in `beats` (2 frames attack, 8 frames decay). */
export function punch(frame, beats, amount = 0.06) {
  const b = beatAt(frame);
  let s = 0;
  for (const k of beats) if (b >= k) s = Math.max(s, 1 - (b - k) / 0.35);
  return [1 + amount * s, 0];
}

/** Decaying left/right wobble starting at beat k0. */
export function wobble(frame, k0, amp = 1, decay = 0.7) {
  const d = beatAt(frame) - k0;
  if (d < 0) return 0;
  return amp * Math.sin(d * Math.PI * 2 * 1.6) * Math.exp(-d / decay);
}

// ---------------------------------------------------------------- camera
// A camera is {cx, cy, z} in content pixels: (cx, cy) sits in the canvas centre at zoom z (1 = contain).
export const camScale = (cam) => cam.z * FIT;
export const plateStyle = (cam) => {
  const s = camScale(cam);
  return {transform: `translate(${W / 2 - cam.cx * s}px, ${H / 2 - cam.cy * s}px) scale(${s})`, transformOrigin: '0 0'};
};
/** Canvas position of content point (x, y) under `cam`. */
export const project = (cam, x, y) => {
  const s = camScale(cam);
  return [(x - cam.cx) * s + W / 2, (y - cam.cy) * s + H / 2];
};
/** Camera that puts content rect (x, y, w, h) into a canvas rect, zoomed by `extra` and eased by p. */
export function cameraFor(keys, frame, ease) {
  const val = (i) => keyed(frame, keys.map((k) => [k[0], k[i]]), ease);
  return {cx: val(1), cy: val(2), z: val(3)};
}

// ---------------------------------------------------------------- deterministic pseudo random
export const rnd = (seed) => {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};

export const FONT = '"Noto Sans SC", "Microsoft YaHei", "SimHei", sans-serif';
export const stampText = (size, color, stroke = '#111') => ({
  fontFamily: FONT, fontWeight: 900, fontSize: size, color,
  WebkitTextStroke: `${Math.max(3, size * 0.09)}px ${stroke}`, paintOrder: 'stroke fill',
  lineHeight: 1.1, whiteSpace: 'nowrap',
});
