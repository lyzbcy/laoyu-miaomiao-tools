// Reusable scene parts: footage with a virtual camera, magnifier, glass, stickers, stamps, danmaku, finger.
import React from 'react';
import {AbsoluteFill, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame, Easing, interpolate} from 'remotion';
import {
  TL, W, H, FPS, CROP_W, CROP_H, beatAt, prog, pop, plateStyle, project, rnd, clamp, frameAt,
  FONT,
} from './lib';
import stickerMeta from './stickers.generated.json';

const media = (p) => staticFile(p);

/** Footage clip (already speed-mapped to its beat range by prep.py) under a virtual camera. */
export function Shot({id, at, beats, frames, startFrom = 0, cam, fill = true, children, style, name}) {
  const clip = TL.clips.find((c) => c.id === id);
  const frame = useCurrentFrame();
  const from = frameAt(at);
  const c = typeof cam === 'function' ? cam(frame) : cam;
  return (
    <Sequence from={from} durationInFrames={frames || frameAt(at + beats) - from} name={name || id}>
      <AbsoluteFill style={style}>
        {fill && <Img src={media(clip.poster)} style={{position: 'absolute', width: W, height: H}} />}
        <AbsoluteFill style={plateStyle(c)}>
          <OffthreadVideo src={media(clip.src)} startFrom={startFrom} style={{width: CROP_W, height: CROP_H}} />
        </AbsoluteFill>
        {children}
      </AbsoluteFill>
    </Sequence>
  );
}

/** A content frame as still backdrop. */
export function Still({src, at, beats, cam, blur = 0, dim = 0, zoom = 1, style, children, name}) {
  const frame = useCurrentFrame();
  const from = frameAt(at);
  const c = {...cam, z: cam.z * zoom};
  return (
    <Sequence from={from} durationInFrames={frameAt(at + beats) - from} name={name || src}>
      <AbsoluteFill style={style}>
        <AbsoluteFill style={plateStyle(c)}>
          <Img src={media(src)} style={{width: CROP_W, height: CROP_H, filter: blur ? `blur(${blur}px)` : undefined}} />
        </AbsoluteFill>
        <AbsoluteFill style={{background: `rgba(8,8,18,${dim})`}} />
        {children}
      </AbsoluteFill>
    </Sequence>
  );
}

/** Magnifier: a round lens at canvas (x, y) showing content point `target` at zoom z. Slides in at beat `at`. */
export function Lens({at, out, x, y, r, target, z = 2.2, clip, clipAt, startFrom = 0, image, slide = 120, ring = '#fff', glow, children}) {
  const frame = useCurrentFrame();
  if (frame < frameAt(at) || (out && beatAt(frame) >= out)) return null;
  const p = pop(frame, at, {damping: 14, stiffness: 150}) * (out ? 1 - prog(frame, out - 0.2, out) : 1);
  const s = z * (W / CROP_W);
  const [tx, ty] = target;
  const src = image ? (
    <Img src={media(image)} style={{position: 'absolute', width: CROP_W, height: CROP_H}} />
  ) : (
    // the clip's own clock: inside a Sequence the frame counts from the shot's start, exactly like in Shot
    <Sequence from={frameAt(clipAt)} layout="none">
      <OffthreadVideo src={media(TL.clips.find((c) => c.id === clip).src)} startFrom={startFrom}
                      style={{position: 'absolute', width: CROP_W, height: CROP_H}} />
    </Sequence>
  );
  return (
    <div style={{position: 'absolute', left: x - r, top: y - r + (1 - p) * slide, width: 2 * r, height: 2 * r, opacity: p,
                 transform: `scale(${0.3 + 0.7 * p})`, transformOrigin: '50% 100%'}}>
      <div style={{position: 'absolute', inset: 0, borderRadius: '50%', overflow: 'hidden',
                   border: `6px solid ${ring}`, boxShadow: '0 18px 40px rgba(0,0,0,.5), 0 0 0 3px rgba(0,0,0,.55), inset 0 0 40px rgba(0,0,0,.35)'}}>
        <div style={{position: 'absolute', width: CROP_W, height: CROP_H, transform: `translate(${r - tx * s}px, ${r - ty * s}px) scale(${s})`, transformOrigin: '0 0'}}>
          {src}
        </div>
        <div style={{position: 'absolute', inset: 0, borderRadius: '50%',
                     background: 'linear-gradient(135deg, rgba(255,255,255,.35) 0%, rgba(255,255,255,.06) 38%, rgba(0,0,0,0) 60%)'}} />
      </div>
      {glow ? <div style={{position: 'absolute', inset: -14, borderRadius: '50%', boxShadow: `0 0 40px 10px ${glow}`}} /> : null}
      {children}
    </div>
  );
}

export const glassStyle = (radius = 26) => ({
  background: 'linear-gradient(135deg, rgba(255,255,255,.26) 0%, rgba(255,255,255,.10) 55%, rgba(255,255,255,.18) 100%)',
  WebkitBackdropFilter: 'blur(24px) saturate(1.35)', backdropFilter: 'blur(24px) saturate(1.35)',
  border: '2px solid rgba(255,255,255,.55)', borderRadius: radius,
  boxShadow: '0 20px 50px rgba(0,0,0,.38), inset 0 2px 0 rgba(255,255,255,.6), inset 0 -10px 24px rgba(0,0,0,.12)',
});

/** Frosted card centred on (x, y), popping in at beat `at`. */
export function Glass({at, out, x, y, w, h, rot = 0, children, style, slide = 0, radius}) {
  const frame = useCurrentFrame();
  if (frame < frameAt(at) || (out && beatAt(frame) >= out)) return null;
  const p = pop(frame, at);
  return (
    <div style={{position: 'absolute', left: x - w / 2, top: y - h / 2 + (1 - p) * slide, width: w, height: h,
                 transform: `rotate(${rot}deg) scale(${0.6 + 0.4 * p})`, ...glassStyle(radius), ...style}}>
      {children}
    </div>
  );
}

/** Bilingual text block: big Chinese line + small uppercase English line. */
export function Bi({zh, en, size = 52, color = '#fff', align = 'center', enColor, gap = 6, zhWeight = 900, style}) {
  const shadow = {textShadow: '0 3px 10px rgba(0,0,0,.55), 0 1px 2px rgba(0,0,0,.8)'};
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: align === 'center' ? 'center' : 'flex-start', gap, ...style}}>
      <div style={{fontFamily: FONT, fontWeight: zhWeight, fontSize: size, color, lineHeight: 1.15, letterSpacing: 2, ...shadow}}>{zh}</div>
      {en ? <div style={{fontFamily: FONT, fontWeight: 700, fontSize: size * 0.46, color: enColor || color, opacity: 0.92,
                         letterSpacing: 3, textTransform: 'uppercase', lineHeight: 1.2, ...shadow}}>{en}</div> : null}
    </div>
  );
}

/** One of the 精选表情 stickers, centred on (x, y) with height h, springing in at beat `at`. */
export function Sticker({name, x, y, h = 220, at, rot = 0, exit, slide = 70, flip = false, bob = true, style}) {
  const frame = useCurrentFrame();
  if (frame < frameAt(at) || (exit && beatAt(frame) >= exit)) return null;
  const p = pop(frame, at);
  const b = beatAt(frame);
  const [w0, h0] = stickerMeta[name];
  const w = (h * w0) / h0;
  let dy = (1 - p) * slide, sc = 0.2 + 0.8 * p;
  if (bob) dy += Math.sin((b - at) * Math.PI * 2) * 5;
  if (exit) {
    const q = prog(frame, exit - 0.25, exit);
    sc *= 1 - q; dy -= q * 80;
  }
  return (
    <Img src={media(`stickers/${name}.png`)}
         style={{position: 'absolute', left: x - w / 2, top: y - h / 2 + dy, width: w, height: h,
                 transform: `rotate(${rot}deg) scale(${flip ? -sc : sc},${sc})`,
                 filter: 'drop-shadow(0 12px 14px rgba(0,0,0,.45))', ...style}} />
  );
}

/** Rubber-stamp word slamming in at beat `at`. */
export function Stamp({at, x = W / 2, y = H / 2, zh, en, color = '#FF4D3D', rot = -12, size = 170, box = true, hold}) {
  const frame = useCurrentFrame();
  if (frame < frameAt(at) || (hold && beatAt(frame) >= at + hold)) return null;
  const t = prog(frame, at, at + 0.22);
  const s = interpolate(t, [0, 1], [2.8, 1], {easing: Easing.out(Easing.cubic)});
  const op = interpolate(t, [0, 0.25], [0, 1], {extrapolateRight: 'clamp'});
  const ring = prog(frame, at, at + 0.5);
  return (
    <div style={{position: 'absolute', left: x, top: y, transform: `translate(-50%,-50%) rotate(${rot}deg) scale(${s})`, opacity: op}}>
      {box ? <div style={{position: 'absolute', left: -size * 1.55, top: -size * 0.78, width: size * 3.1, height: size * 1.56,
                           border: `${size * 0.05}px solid ${color}`, borderRadius: size * 0.12,
                           boxShadow: `inset 0 0 0 ${size * 0.02}px rgba(0,0,0,.25)`}} /> : null}
      <Bi zh={zh} en={en} size={size} color={color} enColor="#fff" style={{position: 'relative'}} />
      {ring < 1 ? <div style={{position: 'absolute', left: -10, top: -10, width: 20, height: 20, borderRadius: '50%',
                               border: `6px solid ${color}`, transform: `scale(${1 + ring * 14})`, opacity: 1 - ring}} /> : null}
    </div>
  );
}

const STAR = (n, R, r) => Array.from({length: n * 2}, (_, i) => {
  const a = (Math.PI * i) / n - Math.PI / 2, q = i % 2 ? r : R;
  return `${(Math.cos(a) * q).toFixed(1)},${(Math.sin(a) * q).toFixed(1)}`;
}).join(' ');

/** Comic explosion with a word, bursting at beat `at`. */
export function Burst({at, x, y, zh = '砰！', en, color = '#FFD400', ink = '#111', size = 180, rot = 0, hold = 0.5}) {
  const frame = useCurrentFrame();
  if (frame < frameAt(at) || beatAt(frame) >= at + hold) return null;
  const p = pop(frame, at, {damping: 9, stiffness: 260});
  const R = size, r = size * (0.62 + 0.06 * Math.sin(beatAt(frame) * 20));
  return (
    <div style={{position: 'absolute', left: x, top: y, transform: `translate(-50%,-50%) rotate(${rot}deg) scale(${p})`}}>
      <svg width={R * 2.4} height={R * 2.4} viewBox="-120 -120 240 240" style={{position: 'absolute', left: -R * 1.2, top: -R * 1.2, overflow: 'visible'}}>
        <polygon points={STAR(11, 118, r / R * 118)} fill={color} stroke={ink} strokeWidth={5} strokeLinejoin="round" />
        <polygon points={STAR(11, 100, r / R * 84)} fill="#fff" opacity={0.35} />
      </svg>
      <div style={{position: 'absolute', left: -R * 1.2, top: -R * 1.2, width: R * 2.4, height: R * 2.4, display: 'flex',
                   alignItems: 'center', justifyContent: 'center'}}>
        <Bi zh={zh} en={en} size={size * 0.62} color="#111" enColor="#111" gap={0}
            style={{transform: `rotate(${-rot * 0.4}deg)`}} />
      </div>
    </div>
  );
}

''/** Cartoon speech bubble whose tail tip sits on (x, y); `tx` shifts the tail from the bubble centre. */
export function Bubble({at, x, y, w = 520, zh, en, tx = 0, hold, size = 46}) {
  const frame = useCurrentFrame();
  if (frame < frameAt(at) || (hold && beatAt(frame) >= at + hold)) return null;
  const p = pop(frame, at, {damping: 11, stiffness: 170});
  return (
    <div style={{position: 'absolute', left: x, top: y, transform: `translate(-50%,-100%) scale(${p})`, transformOrigin: '50% 100%'}}>
      <div style={{background: '#fff', border: '5px solid #111', borderRadius: 34, padding: '20px 34px', width: w,
                   boxShadow: '0 16px 30px rgba(0,0,0,.35)'}}>
        <Bi zh={zh} en={en} size={size} color="#111" enColor="#444" />
      </div>
      <svg width="90" height="62" viewBox="0 0 90 62" style={{display: 'block', marginLeft: w / 2 + tx - 45, marginTop: -5, overflow: 'visible'}}>
        <polygon points="6,0 84,0 40,58" fill="#fff" stroke="#111" strokeWidth="5" strokeLinejoin="round" />
        <line x1="10" y1="0" x2="80" y2="0" stroke="#fff" strokeWidth="9" />
      </svg>
    </div>
  );
}

/** Radial sparkles bursting from (x, y) at beat `at`. */
export function Sparkles({at, x, y, n = 14, spread = 220, color = '#FFE680', dur = 0.7, seed = 1}) {
  const frame = useCurrentFrame();
  const b = beatAt(frame);
  if (b < at || b >= at + dur) return null;
  const t = (b - at) / dur;
  return (
    <>
      {Array.from({length: n}, (_, i) => {
        const a = rnd(seed + i * 3.1) * Math.PI * 2, d = spread * (0.45 + rnd(seed + i * 7.7) * 0.55);
        const sz = (10 + rnd(seed + i * 1.9) * 16) * (1 - t * 0.5);
        return (
          <svg key={i} width={sz * 2} height={sz * 2} viewBox="-10 -10 20 20"
               style={{position: 'absolute', left: x + Math.cos(a) * d * t - sz, top: y + Math.sin(a) * d * t - sz,
                       opacity: 1 - t * t, transform: `rotate(${t * 180 + a * 60}deg)`}}>
            <path d="M0,-9 C1.5,-3 3,-1.5 9,0 C3,1.5 1.5,3 0,9 C-1.5,3 -3,1.5 -9,0 C-3,-1.5 -1.5,-3 0,-9 Z" fill={color} stroke="#111" strokeWidth={1} />
          </svg>
        );
      })}
    </>
  );
}

/** Anime speed lines from (x, y) for `dur` beats. */
export function SpeedLines({at, x, y, dur = 0.45, n = 36, color = 'rgba(255,255,255,.85)', r0 = 260}) {
  const frame = useCurrentFrame();
  const b = beatAt(frame);
  if (b < at || b >= at + dur) return null;
  const t = (b - at) / dur, k = Math.min(1, t * 4) * (1 - Math.max(0, t - 0.6) / 0.4);
  return (
    <svg width={W} height={H} style={{position: 'absolute', inset: 0, opacity: k}}>
      {Array.from({length: n}, (_, i) => {
        const a = (i / n) * Math.PI * 2 + rnd(i) * 0.1, w = 3 + rnd(i + 50) * 9;
        return <polygon key={i} points={`${x + Math.cos(a - 0.004) * r0},${y + Math.sin(a - 0.004) * r0} ${x + Math.cos(a + 0.004) * r0},${y + Math.sin(a + 0.004) * r0} ${x + Math.cos(a) * 1900},${y + Math.sin(a) * 1900}`} fill={color} />;
      })}
    </svg>
  );
}

/** Full-frame light flash on each beat in `beats`. */
export function Flash({beats, color = '#fff', peak = 0.75, decay = 0.14}) {
  const frame = useCurrentFrame();
  const b = beatAt(frame);
  let a = 0;
  for (const k of beats) if (b >= k) a = Math.max(a, 1 - (b - k) / decay);
  if (a <= 0) return null;
  return <AbsoluteFill style={{background: color, opacity: a * peak, pointerEvents: 'none'}} />;
}

/** Coloured vignette (danger / tension) fading in at `at` and out at `out`. */
export function Vignette({at, out, color = 'rgba(255,0,0,.55)', strength = 0.9}) {
  const frame = useCurrentFrame();
  if (frame < frameAt(at) || (out && beatAt(frame) >= out)) return null;
  const a = prog(frame, at, at + 0.2) * (out ? 1 - prog(frame, out - 0.2, out) : 1);
  return <AbsoluteFill style={{background: `radial-gradient(ellipse at center, rgba(0,0,0,0) 45%, ${color} 100%)`, opacity: a * strength}} />;
}

/** Small slanted yellow ribbon with a black border, top-left, scrolling `text` (the channel name). */
export function Ribbon({text}) {
  const frame = useCurrentFrame();
  const w = 250, h = 50, fold = 22;
  const period = (text.length + 1) * 26;                   // one repeat: name + a full-width space
  const marquee = Array(3).fill(text).join('　');
  const shift = ((frame / FPS) * 70) % period;
  return (
    <div style={{position: 'absolute', left: 40, top: 26, width: w + fold * 2, height: h + 26, transform: 'rotate(-7deg)', transformOrigin: '0 0'}}>
      <svg width={w + fold * 2 + 10} height={h + 30} viewBox={`-5 -14 ${w + fold * 2 + 10} ${h + 30}`} style={{position: 'absolute', overflow: 'visible'}}>
        <path d={`M0,0 L${w},0 L${w + fold},-12 L${w + fold},${h + 12} L${w},${h} L0,${h} L${-fold},${h + 12} L${-fold},-12 Z`} fill="#B8940A" stroke="#111" strokeWidth="4" strokeLinejoin="round" />
        <path d={`M${w + 4},2 L${w + fold - 4},-7 L${w + fold - 4},${h + 7} L${w + 4},${h - 2} Z`} fill="#7A5E05" />
        <path d={`M-4,2 L${-fold + 4},-7 L${-fold + 4},${h + 7} L-4,${h - 2} Z`} fill="#7A5E05" />
        <rect x="0" y="0" width={w} height={h} fill="#FFD400" stroke="#111" strokeWidth="4" />
      </svg>
      <div style={{position: 'absolute', left: 12, top: 8, width: w - 24, height: h - 16, overflow: 'hidden'}}>
        <div style={{fontFamily: FONT, fontWeight: 900, fontSize: 26, color: '#111', whiteSpace: 'nowrap', lineHeight: `${h - 16}px`,
                     transform: `translateX(${-shift}px)`}}>{marquee}</div>
      </div>
    </div>
  );
}

/** Simulated Bilibili-style danmaku; lanes and timing come from timeline.py. */
export function Danmaku() {
  const frame = useCurrentFrame();
  const t = frame / FPS;
  return (
    <>
      {TL.danmaku.map((d, i) => {
        const dt = t - d.t;
        if (dt < 0 || dt >= d.dur) return null;
        const x = W - ((W + d.w) * dt) / d.dur;
        return (
          <div key={i} style={{position: 'absolute', left: x, top: d.y, fontSize: d.size, color: d.color, whiteSpace: 'nowrap',
                               fontFamily: '"SimHei", "Microsoft YaHei", sans-serif', fontWeight: 400, lineHeight: 1.2, letterSpacing: 1,
                               WebkitTextStroke: `${d.size * 0.075}px rgba(0,0,0,.9)`, paintOrder: 'stroke fill',
                               textShadow: '0 0 3px rgba(0,0,0,.5)'}}>{d.text}</div>
        );
      })}
    </>
  );
}

/** Cartoon glove hand with the index finger up (tip at the top centre of the box). */
export function Hand({x, y, h = 190, rot = 0, scale = 1, style}) {
  const w = (h * 132) / 170;
  return (
    <svg width={w} height={h} viewBox="0 0 132 170" style={{position: 'absolute', left: x - w / 2, top: y - h, overflow: 'visible',
             transform: `rotate(${rot}deg) scale(${scale})`, transformOrigin: '50% 0', filter: 'drop-shadow(0 10px 10px rgba(0,0,0,.45))', ...style}}>
      <path d="M46 20 a13 13 0 0 1 26 0 v58 h14 a34 34 0 0 1 34 34 v6 a44 44 0 0 1 -44 44 h-20 a44 44 0 0 1 -44 -44 v-10 a16 16 0 0 1 5 -12 l-7 -8 a10 10 0 0 1 14 -14 l10 10 a13 13 0 0 1 12 -8 z"
            fill="#fff" stroke="#111" strokeWidth="6" strokeLinejoin="round" />
      <path d="M76 92 q16 6 30 22 M70 112 q18 6 32 24 M66 132 q16 6 28 20" fill="none" stroke="#111" strokeWidth="4" strokeLinecap="round" />
    </svg>
  );
}

/** Round target dot for the finger interaction at (x, y). */
export function Dot({x, y, r = 44, color = '#FFD400', pulse = 0}) {
  return (
    <div style={{position: 'absolute', left: x - r, top: y - r, width: 2 * r, height: 2 * r, borderRadius: '50%',
                 background: color, border: '6px solid #111', boxShadow: '0 8px 18px rgba(0,0,0,.4)',
                 transform: `scale(${1 + pulse * 0.25})`}}>
      <div style={{position: 'absolute', inset: r * 0.3, borderRadius: '50%', border: '4px solid rgba(17,17,17,.55)'}} />
    </div>
  );
}

/** Falling confetti for `dur` beats from beat `at`. */
export function Confetti({at, dur, n = 70, seed = 3}) {
  const frame = useCurrentFrame();
  const b = beatAt(frame);
  if (b < at || b >= at + dur) return null;
  const t = (b - at) / dur;
  const colors = ['#FFD400', '#FF4D3D', '#3EC1F3', '#7CE577', '#FF8AD8', '#fff'];
  return (
    <>
      {Array.from({length: n}, (_, i) => {
        const x0 = rnd(seed + i) * W, vy = 900 + rnd(seed + i * 2.3) * 900, vx = (rnd(seed + i * 3.7) - 0.5) * 260;
        const y = -60 + vy * t * dur * 0.5 + Math.sin(t * 12 + i) * 30;
        const rot = t * 720 * (rnd(seed + i * 5.1) > 0.5 ? 1 : -1);
        return <div key={i} style={{position: 'absolute', left: x0 + vx * t * dur * 0.5, top: y, width: 16, height: 26, borderRadius: 3,
                                    background: colors[i % colors.length], transform: `rotate(${rot}deg) scaleX(${Math.cos(rot / 40)})`, opacity: Math.min(1, (1 - t) * 4)}} />;
      })}
    </>
  );
}
