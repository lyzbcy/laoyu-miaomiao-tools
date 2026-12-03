// Reusable scene parts. Every part takes beats, reads the clock itself and draws nothing outside its span.
// Two kinds of position: canvas pixels (x, y as authored), or `on: [x, y]` = a point of the game picture that is
// projected through the camera every frame, so the marker sticks to its unit while the camera moves.
import React from 'react';
import {AbsoluteFill, Img, OffthreadVideo, staticFile, useCurrentFrame} from 'remotion';
import {Easing, interpolate} from 'remotion';
import {
  TL, W, H, CROP_W, CROP_H, FONT, FONT_EN, beatAt, frameAt, prog, pop, decay, clamp, lerp, rnd, smooth,
  cameraAt, plateStyle, rectStyle, project, stampText,
} from './lib';
import stickerMeta from './stickers.generated.json';

const media = (p) => staticFile(p);
/** True while frame f is inside an event's span. */
const on = (f, e) => f >= frameAt(e.beat) && f < frameAt(e.out);
const easeOut2 = (x) => { const t = clamp(x); return 1 - (1 - t) ** 3; };
const easeIn2 = (x) => { const t = clamp(x); return 1 - (1 - t) ** 2; };
export const EMOJI_FONT = '"Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif';

export const glassDark = {
  background: 'linear-gradient(130deg, rgba(38,31,32,.88), rgba(22,22,34,.80))',
  backdropFilter: 'blur(14px)', WebkitBackdropFilter: 'blur(14px)',
  boxShadow: '0 10px 26px rgba(8,10,20,.45), inset 0 1px 1px rgba(255,255,255,.28)',
};
export const glassLight = {
  background: 'linear-gradient(135deg, rgba(255,255,255,.28) 0%, rgba(255,255,255,.10) 55%, rgba(255,255,255,.18) 100%)',
  backdropFilter: 'blur(24px) saturate(1.35)', WebkitBackdropFilter: 'blur(24px) saturate(1.35)',
  border: '2px solid rgba(255,255,255,.55)',
  boxShadow: '0 20px 50px rgba(0,0,0,.38), inset 0 2px 0 rgba(255,255,255,.6), inset 0 -10px 24px rgba(0,0,0,.12)',
};

/** The footage (or a still) of one timeline shot under the virtual camera. Mount it inside a Sequence. */
const FILL = {width: '100%', height: '100%'};
const BLUR = {...FILL, filter: 'blur(26px) brightness(.72)', transform: 'scale(1.08)'};   // behind the held-up rule card

export function ShotBody({shot}) {
  const f = useCurrentFrame();                         // counts from the clip's frame 0; a hit clip starts before its beat
  const cam = cameraAt(shot, beatAt(shot.start - shot.pre + f));
  return (                                                 // the frame fills the plate, the plate carries the zoom
    <AbsoluteFill style={plateStyle(cam)}>
      {shot.frozen
        ? <Img src={media(`stills/${shot.frozen}.png`)} style={shot.tag === 'card' ? BLUR : FILL} />
        : <OffthreadVideo src={media(`clips/${shot.id}.mp4`)} style={FILL} />}
    </AbsoluteFill>
  );
}

// ---------------------------------------------------------------- anchored to the game picture
export function Box({e, f, shot}) {
  const b = beatAt(f), cam = cameraAt(shot, b);
  const r = rectStyle(cam, e.roi);
  const p = easeIn2(prog(f, e.beat, e.beat + 0.3)), q = prog(f, e.out - 0.22, e.out);
  const beat = Math.max(0, Math.cos((b - e.beat) * Math.PI * 2)) * (b >= e.beat ? 1 : 0);   // breathes on every beat
  return (
    <div style={{position: 'absolute', left: r.left, top: r.top, width: r.width, height: r.height, boxSizing: 'border-box',
                 transform: `scale(${(0.7 + 0.3 * p) * (1 + 0.025 * beat) * (1 - q)})`, opacity: p * (1 - q),
                 border: `${e.thick}px solid ${e.color}`, borderRadius: e.r,
                 boxShadow: `0 0 0 3px rgba(0,0,0,.5), 0 0 ${22 + 14 * beat}px ${e.color}77, inset 0 0 24px ${e.color}33`}} />
  );
}

export function Ring({e, f, shot}) {
  const b = beatAt(f), t = prog(f, e.beat, e.out);
  const [x, y] = project(cameraAt(shot, b), e.on[0], e.on[1]);
  const rad = 70 + 300 * easeOut2(t);
  return (
    <div style={{position: 'absolute', left: x - rad, top: y - rad, width: 2 * rad, height: 2 * rad, borderRadius: '50%',
                 boxSizing: 'border-box', border: `${3 + 12 * (1 - t)}px solid #FFE08B`, opacity: (1 - t) * 0.95,
                 boxShadow: '0 0 30px #FFE08B, inset 0 0 24px #FFE08B'}} />
  );
}

export function Emoji({e, f, shot}) {
  const b = beatAt(f);
  const p = pop(f, e.beat, {damping: 10, stiffness: 230});
  const q = prog(f, e.out - 0.2, e.out);
  let [x, y] = e.on ? project(cameraAt(shot, b), e.on[0], e.on[1]) : [e.x, e.y];
  const life = clamp((b - e.beat) / (e.out - e.beat));
  if (e.on && e.to) {                                   // follows a unit that walks: from `on` to `to` over the span
    const [x1, y1] = project(cameraAt(shot, b), e.to[0], e.to[1]);
    x = lerp(x, x1, life); y = lerp(y, y1, life);
  }
  if (e.anim === 'rise') y -= 80 * life;
  let t = `scale(${(0.3 + 0.7 * p) * (1 - q)})`;
  if (e.anim === 'flip') t += ` rotateY(${(1 - p) * 180}deg)`;
  if (e.anim === 'wiggle') t += ` rotate(${Math.sin((b - e.beat) * Math.PI * 4) * 14 * (1 - life)}deg)`;
  return (
    <div style={{position: 'absolute', left: x - e.size / 2, top: y - e.size / 2, width: e.size, height: e.size * 1.15,
                 display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: e.size, lineHeight: 1,
                 fontFamily: EMOJI_FONT, transform: t, transformOrigin: '50% 50%', opacity: clamp(p * 2.5) * (1 - q),
                 filter: 'drop-shadow(0 6px 6px rgba(0,0,0,.45))'}}>{e.glyph}</div>
  );
}

/** A prop that falls onto game point `on`, bounces on the next two beats, then swells into a wipe at `cut`. */
export function Apple({e, f, shot}) {
  const b = beatAt(f), cut = e.cut;
  const [tx, ty] = e.on && shot ? project(cameraAt(shot, b), e.on[0], e.on[1]) : [960, 540];
  const size = 250;
  let x = tx, y = ty, s = 1, rot = 0, op = 1, sq = 1;
  if (b < cut) {
    const drop = easeIn2(prog(f, e.beat, e.beat + 1));                 // 96 -> 97: falls in from the top right
    x = tx + 520 * (1 - drop); y = ty - 760 * (1 - drop); rot = -38 * (1 - drop);
    for (const [k0, k1, hgt] of [[e.beat + 1, e.beat + 2, 150], [e.beat + 2, e.beat + 3, 70]]) {   // two bounces
      if (b >= k0 && b < k1) y -= hgt * Math.sin(prog(f, k0, k1) * Math.PI);
      const land = decay(f, k1, k1 + 0.25);
      sq *= 1 - 0.28 * land;
    }
    sq *= 1 - 0.3 * decay(f, e.beat + 1, e.beat + 1.25);
    const swell = easeIn2(prog(f, cut - 0.4, cut));                     // the last of the four beats: it swallows the frame
    s = 1 + 13 * swell; rot = 30 * swell;
    x = lerp(x, W / 2, swell); y = lerp(y, H / 2, swell);
  } else {
    const away = easeOut2(prog(f, cut, cut + 0.7));
    s = 14 * (1 - away) + 0.2; op = 1 - easeIn2(prog(f, cut + 0.25, cut + 0.6));   // gone, and the new scene is under it
    x = W / 2; y = H / 2; rot = 30 * (1 - away);
  }
  return (
    <div style={{position: 'absolute', left: x - size / 2, top: y - size / 2, width: size, height: size * 1.15,
                 display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: size, lineHeight: 1,
                 fontFamily: EMOJI_FONT, opacity: op, transformOrigin: '50% 78%',
                 transform: `translate(-50%, 0) rotate(${rot}deg) scale(${s}, ${s * sq}) translate(50%, 0)`,
                 filter: s > 3 ? undefined : 'drop-shadow(0 16px 14px rgba(0,0,0,.5))'}}>🍎</div>
  );
}

// ---------------------------------------------------------------- canvas space
const SLOT = {
  bl: (h) => [250, H - 40 - h / 2],
  br: (h) => [W - 250, H - 40 - h / 2],
  tr: (h) => [W - 230, 150 + h / 2],
};

/** One of the 精选表情 stickers in a screen corner; springs in on its beat, bobs once per beat. */
export function Sticker({e, f}) {
  const b = beatAt(f), p = pop(f, e.beat), q = prog(f, e.out - 0.22, e.out);
  const [w0, h0] = stickerMeta[e.name];
  const h = e.h * (0.25 + 0.75 * p) * (1 - q), w = (w0 * h) / h0;
  const [x, y] = SLOT[e.slot](e.h);
  const bob = Math.sin((b - e.beat) * Math.PI * 2) * 5;
  return (
    <Img src={media(`stickers/${e.name}.png`)}
         style={{position: 'absolute', left: x - w / 2, top: y - e.h / 2 + (1 - p) * 70 - q * 70 + bob, width: w, height: h,
                 transformOrigin: '50% 100%', transform: `rotate(${e.rot - 14 * (1 - p)}deg)`, opacity: clamp(p * 2) * (1 - q),
                 filter: 'drop-shadow(0 12px 14px rgba(0,0,0,.45))'}} />
  );
}

/** Short caption in a frosted pill (Chinese line + small English line). */
export function Label({e, f}) {
  const p = pop(f, e.beat, {damping: 14, stiffness: 170}), q = prog(f, e.out - 0.2, e.out);
  return (
    <div style={{position: 'absolute', left: e.x, top: e.y, transform: `translate(-50%,-50%) scale(${(0.6 + 0.4 * p) * (1 - q)})`,
                 opacity: clamp(p * 1.6) * (1 - q), whiteSpace: 'nowrap', textAlign: 'center', padding: '6px 30px 9px',
                 borderRadius: 24, ...glassDark, border: `2px solid ${e.color}`, color: e.color, fontSize: e.size,
                 fontWeight: 800, letterSpacing: 2, lineHeight: 1.15, fontFamily: FONT}}>
      {e.text}
      {e.en ? <div style={{fontSize: e.size * 0.42, fontFamily: FONT_EN, fontWeight: 700, letterSpacing: 3, opacity: 0.9, marginTop: 2}}>{e.en}</div> : null}
    </div>
  );
}

/** A word slammed onto the picture like a rubber stamp; holds, then drops out. */
export function Stamp({e, f}) {
  const t = prog(f, e.beat, e.beat + 0.25), q = prog(f, e.out - 0.2, e.out);
  const s = interpolate(t, [0, 1], [2.6, 1], {easing: Easing.out(Easing.cubic), extrapolateRight: 'clamp'});
  const op = interpolate(t, [0, 0.3], [0, 1], {extrapolateRight: 'clamp'});
  const ring = prog(f, e.beat, e.beat + 0.6);
  const jitter = (1 - t) * Math.sin(f * 2.3) * 10;
  return (
    <div style={{position: 'absolute', left: e.x + jitter, top: e.y, transform: `translate(-50%,-50%) rotate(${e.rot}deg) scale(${s * (1 - q)})`,
                 opacity: op * (1 - q), textAlign: 'center'}}>
      <div style={{...stampText(e.size, e.color), textShadow: '0 7px 0 rgba(0,0,0,.28)'}}>{e.text}</div>
      {e.en ? <div style={{fontFamily: FONT_EN, fontWeight: 900, fontSize: e.size * 0.34, letterSpacing: e.size * 0.06, color: '#fff',
                           WebkitTextStroke: `${Math.max(2, e.size * 0.03)}px #111`, paintOrder: 'stroke fill', whiteSpace: 'nowrap', marginTop: 2}}>{e.en}</div> : null}
      {ring < 1 ? <div style={{position: 'absolute', left: '50%', top: '50%', width: 20, height: 20, borderRadius: '50%', boxSizing: 'border-box',
                               border: `6px solid ${e.color}`, transform: `translate(-50%,-50%) scale(${1 + ring * 16})`, opacity: 1 - ring}} /> : null}
    </div>
  );
}

const STAR = (n, R, r) => Array.from({length: n * 2}, (_, i) => {
  const a = (Math.PI * i) / n - Math.PI / 2, q = i % 2 ? r : R;
  return `${(Math.cos(a) * q).toFixed(1)},${(Math.sin(a) * q).toFixed(1)}`;
}).join(' ');

/** Comic explosion with a word, for one hit. */
export function Burst({e, f}) {
  const b = beatAt(f), p = pop(f, e.beat, {damping: 9, stiffness: 260}), q = prog(f, e.out - 0.18, e.out);
  const R = e.size, r = R * (0.62 + 0.06 * Math.sin(b * Math.PI * 4));
  return (
    <div style={{position: 'absolute', left: e.x, top: e.y, transform: `translate(-50%,-50%) rotate(${e.rot}deg) scale(${p * (1 - q)})`}}>
      <svg width={R * 2.4} height={R * 2.4} viewBox="-120 -120 240 240" style={{position: 'absolute', left: -R * 1.2, top: -R * 1.2, overflow: 'visible'}}>
        <polygon points={STAR(11, 118, (r / R) * 118)} fill={e.color} stroke="#111" strokeWidth={5} strokeLinejoin="round" />
        <polygon points={STAR(11, 100, (r / R) * 84)} fill="#fff" opacity={0.35} />
      </svg>
      <div style={{position: 'absolute', left: -R * 1.2, top: -R * 1.2, width: R * 2.4, height: R * 2.4, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
        <div style={{...stampText(e.size * 0.64, '#111'), transform: `rotate(${-e.rot * 0.4}deg)`}}>{e.text}</div>
      </div>
    </div>
  );
}

/** Magnified crop of a game still in a frame: the small print, readable. */
export function Detail({e, f}) {
  const p = easeOut2(prog(f, e.beat, e.beat + 0.35)), q = prog(f, e.out - 0.2, e.out);
  const [x, y, w, h] = e.roi, [left, top, width] = e.rect, s = width / w;
  return (
    <div style={{position: 'absolute', left, top, width, height: h * s, opacity: p * (1 - q), transformOrigin: '50% 100%',
                 transform: `translateY(${(1 - p) * 24 - q * 20}px) scale(${(0.86 + 0.14 * p) * (1 - q)})`,
                 borderRadius: 26, overflow: 'hidden', border: `3px solid ${e.stroke}`,
                 boxShadow: '0 16px 46px rgba(8,12,26,.78), 0 0 0 3px rgba(0,0,0,.35), inset 0 0 0 1px rgba(255,255,255,.25)'}}>
      <Img src={media(`stills/${e.still}.png`)} style={{position: 'absolute', width: CROP_W * s, height: CROP_H * s, left: -x * s, top: -y * s}} />
    </div>
  );
}

/** The rule card, taken out of the game frame and held up to the camera: in on its beat, a step closer 1.5 beats later. */
export function CardImg({e, f}) {
  const p = pop(f, e.beat, {damping: 13, stiffness: 170}), q = prog(f, e.out - 0.25, e.out);
  const grow = 1 + 0.3 * easeOut2(prog(f, e.beat + 1.5, e.beat + 3));
  const shine = prog(f, e.beat + 2, e.beat + 3);
  return (
    <>
      <AbsoluteFill style={{background: `rgba(10,14,26,${0.45 * clamp(p * 2) * (1 - q)})`}} />
      <div style={{position: 'absolute', left: 130, top: 54, height: 760, aspectRatio: '560 / 870', opacity: clamp(p * 2.5) * (1 - q),
                   transformOrigin: '30% 40%',
                   transform: `translateY(${(1 - p) * 60}px) rotate(${-14 + 14 * p}deg) scale(${(0.5 + 0.5 * p) * grow * (1 - q)})`,
                   filter: 'drop-shadow(0 24px 44px rgba(0,0,0,.6))'}}>
        <Img src={media('stills/card.png')} style={{width: '100%', height: '100%'}} />
        <div style={{position: 'absolute', inset: 0, borderRadius: 28, overflow: 'hidden', opacity: p > 0.99 ? 1 : 0}}>
          <div style={{position: 'absolute', top: -200, bottom: -200, width: 160, transform: `translateX(${-300 + 1000 * shine}px) rotate(18deg)`,
                       background: 'linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.7), rgba(255,255,255,0))', opacity: shine > 0 && shine < 1 ? 1 : 0}} />
        </div>
      </div>
    </>
  );
}

/** Half-and-half picture for the showdown: ours on the left, theirs on the right, a slash between. */
export function Faceoff({e, f}) {
  const b = beatAt(f), k = e.beat;
  const p = easeOut2(prog(f, k, k + 0.5)), q = 1 - easeIn2(prog(f, e.out - 0.3, e.out));
  const slam = decay(f, k, k + 0.6);
  const half = (img, cam, side) => {
    const r = plateStyle(cam);
    return (
      <div style={{position: 'absolute', top: 0, bottom: 0, [side]: 0, width: (W / 2) * p, overflow: 'hidden'}}>
        <div style={{position: 'absolute', left: r.left - (side === 'right' ? W / 2 : 0), top: r.top, width: r.width, height: r.height}}>
          <Img src={media(`stills/${img}.png`)} style={FILL} />
        </div>
        <AbsoluteFill style={{background: side === 'left' ? 'linear-gradient(90deg, rgba(20,120,160,.28), rgba(10,14,26,.55))' : 'linear-gradient(270deg, rgba(190,60,20,.32), rgba(10,14,26,.55))'}} />
      </div>
    );
  };
  const zoom = 1 + 0.05 * slam + 0.03 * Math.max(0, Math.cos((b - k) * Math.PI * 2));
  return (
    <AbsoluteFill style={{background: '#0b0d14'}}>
      <AbsoluteFill style={{transform: `scale(${zoom * (0.9 + 0.1 * p) * (2 - q)})`, opacity: q}}>
        {half('ours_two', [1310, 480, 2.2], 'left')}
        {half('theirbear', [1170, 390, 3.0], 'right')}
        <svg width={W} height={H} style={{position: 'absolute', inset: 0}} viewBox={`0 0 ${W} ${H}`}>
          <polygon points="930,0 990,0 990,1080 930,1080" fill="#FFE08B" opacity={p} />
          <polygon points="990,0 1002,0 1002,1080 990,1080" fill="#111" opacity={p} />
          <polygon points="918,0 930,0 930,1080 918,1080" fill="#111" opacity={p} />
        </svg>
      </AbsoluteFill>
      <div style={{position: 'absolute', left: W / 2, top: H / 2 - 40, transform: `translate(-50%,-50%) rotate(-8deg) scale(${pop(f, k + 0.1, {damping: 8, stiffness: 240}) * (1 - (1 - q))})`}}>
        <svg width="360" height="360" viewBox="-120 -120 240 240" style={{position: 'absolute', left: -180, top: -180, overflow: 'visible'}}>
          <polygon points={STAR(12, 118, 70)} fill="#FFD400" stroke="#111" strokeWidth={5} strokeLinejoin="round" />
        </svg>
        <div style={{position: 'absolute', left: -180, top: -180, width: 360, height: 360, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
          <div style={{...stampText(190, '#FF4D3D'), transform: 'rotate(8deg)'}}>VS</div>
        </div>
      </div>
      {[e.left, e.right].map((text, i) => (
        <div key={i} style={{position: 'absolute', [i ? 'right' : 'left']: 70, top: 150, transform: `translateY(${(1 - p) * -60}px)`, opacity: p,
                             padding: '8px 28px 12px', borderRadius: 26, ...glassDark, border: `3px solid ${i ? '#FF7A3D' : '#7CE5F5'}`,
                             color: i ? '#FFB08A' : '#a3f4f1', fontFamily: FONT, fontWeight: 900, fontSize: 64, letterSpacing: 3, whiteSpace: 'nowrap',
                             textShadow: '0 3px 10px rgba(0,0,0,.5)'}}>{text}</div>
      ))}
    </AbsoluteFill>
  );
}

const HEART = 'M100 174Q91 165 48 127C-32 54 24 -15 77 18Q91 26 100 41Q122 1 154 12C211 27 211 74 163 125Z';

/** A heart beating over a detail frame: one thump on each beat listed in `thump`. */
export function Heart({e, f}) {
  const thump = e.thump.reduce((a, k) => a + decay(f, k, k + 0.45), 0);
  const p = pop(f, e.beat, {damping: 10, stiffness: 200}), q = prog(f, e.out - 0.2, e.out);
  return (
    <svg viewBox="0 0 200 190" style={{position: 'absolute', left: 318 - 75, top: 272 - 72, width: 150, height: 143,
                                        transform: `scale(${(0.8 + 0.42 * thump) * p * (1 - q)}) rotate(-8deg)`,
                                        opacity: clamp(p * 1.5) * (1 - q), filter: 'drop-shadow(0 8px 22px #8c102a88)'}}>
      <path d={HEART} fill="#ed4968" stroke="#fff3e6" strokeWidth={7} strokeLinejoin="round" />
    </svg>
  );
}

/** The running tally top right: how many of their bears we have taken so far. */
export function Counter({e, f}) {
  const b = beatAt(f);
  const ticks = TL.events.filter((x) => x.kind === 'tick' && b >= x.beat);
  const n = ticks.length, last = ticks[ticks.length - 1];
  const bump = last ? decay(f, last.beat, last.beat + 0.5) : 0;
  const p = pop(f, e.beat), q = prog(f, e.out - 0.3, e.out);
  return (
    <div style={{position: 'absolute', right: 44, top: 26, transformOrigin: '100% 0%', transform: `scale(${(0.5 + 0.5 * p) * (1 + 0.2 * bump) * (1 - q)})`,
                 opacity: clamp(p * 1.5) * (1 - q), display: 'flex', alignItems: 'center', gap: 10, padding: '4px 20px 6px 22px', borderRadius: 999,
                 ...glassDark, border: '2px solid #ffe6a3', fontFamily: FONT, fontWeight: 900, fontSize: 34, color: '#fff3d6', letterSpacing: 2,
                 textShadow: '0 2px 6px rgba(0,0,0,.4)'}}>
      {e.label}
      {[0, 1].map((i) => (
        <span key={i} style={{fontSize: 44, lineHeight: 1, fontFamily: EMOJI_FONT, transform: `scale(${i === n - 1 ? 1 + 0.35 * bump : 1})`,
                              filter: i < n ? 'drop-shadow(0 3px 4px rgba(0,0,0,.4))' : 'grayscale(1) brightness(1.6) contrast(.6)', opacity: i < n ? 1 : 0.55}}>{e.glyph}</span>
      ))}
    </div>
  );
}

/** Confetti from beat to beat; positions come from the index, so every frame is the same on every render. */
export function Confetti({e, f}) {
  const b = beatAt(f), t = (b - e.beat) / (e.out - e.beat);
  const colors = ['#FFD400', '#FF4D3D', '#3EC1F3', '#7CE577', '#FF8AD8', '#fff'];
  const n = 90, dur = (e.out - e.beat) * TL.beatPeriod;
  return (
    <>
      {Array.from({length: n}, (_, i) => {
        const x0 = rnd(3 + i) * W, vy = 420 + rnd(3 + i * 2.3) * 620, vx = (rnd(3 + i * 3.7) - 0.5) * 200;
        const tt = Math.max(0, t - rnd(3 + i * 5.1) * 0.25) * dur;
        const y = -60 + vy * tt + Math.sin(tt * 9 + i) * 26;
        const rot = tt * 540 * (rnd(3 + i * 5.1) > 0.5 ? 1 : -1) + i * 37;
        return <div key={i} style={{position: 'absolute', left: x0 + vx * tt, top: y, width: 16, height: 26, borderRadius: 3,
                                    background: colors[i % colors.length], transform: `rotate(${rot}deg) scaleX(${Math.cos((rot / 540) * Math.PI)})`,
                                    opacity: Math.min(1, tt * 8) * (1 - smooth(t))}} />;
      })}
    </>
  );
}

/** The end card: the title in two lines, a badge, and the same invitation the ribbons carry. */
export function Endcard({e, f}) {
  const k = e.beat;
  const P = (beat, cfg) => pop(f, beat, cfg || {damping: 13, stiffness: 180});
  const promo = TL.promo;
  return (
    <AbsoluteFill style={{fontFamily: FONT}}>
      <AbsoluteFill style={{background: 'linear-gradient(100deg, rgba(10,12,22,.94) 0%, rgba(10,12,22,.84) 46%, rgba(10,12,22,.56) 100%)'}} />
      <div style={{position: 'absolute', left: 120, top: 150}}>
        <div style={{...stampText(150, '#FFE08B'), transformOrigin: '0 50%', transform: `rotate(-4deg) scale(${P(k, {damping: 11, stiffness: 210})})`,
                     opacity: clamp(P(k) * 1.5)}}>{e.title[0]}</div>
        <div style={{...stampText(96, '#fff'), transformOrigin: '0 50%', transform: `rotate(-4deg) scale(${P(k + 0.5, {damping: 11, stiffness: 210})})`,
                     opacity: clamp(P(k + 0.5) * 1.5), marginTop: 18}}>{e.title[1]}</div>
        <div style={{display: 'inline-flex', alignItems: 'center', gap: 14, marginTop: 44, padding: '8px 30px 12px', borderRadius: 999,
                     background: 'linear-gradient(135deg,#ffe593,#f3b53c)', border: '4px solid #111', color: '#2a1a05', fontSize: 62, fontWeight: 900,
                     letterSpacing: 4, transform: `rotate(-3deg) scale(${P(k + 1)})`, opacity: clamp(P(k + 1) * 1.5),
                     boxShadow: '0 14px 30px rgba(0,0,0,.4)'}}>{e.badge}</div>
      </div>
      <div style={{position: 'absolute', right: 80, top: 150, width: 900, boxSizing: 'border-box', padding: '34px 40px 36px', borderRadius: 38,
                   ...glassLight, transform: `translateX(${(1 - P(k + 2, {damping: 14, stiffness: 170})) * 90}px)`, opacity: clamp(P(k + 2) * 1.5)}}>
        <div style={{fontSize: 34, lineHeight: 1.5, color: '#fff8e8', fontWeight: 700, textShadow: '0 2px 8px rgba(0,0,0,.5)'}}>{promo}</div>
        <div style={{display: 'flex', gap: 18, marginTop: 26}}>
          {e.chips.map((t, i) => (
            <div key={t} style={{padding: '8px 22px 10px', borderRadius: 18, background: 'rgba(255,224,139,.94)', border: '3px solid #111', color: '#1d1408',
                                 fontSize: 32, fontWeight: 900, transform: `scale(${P(k + 3 + i * 0.5)})`, opacity: clamp(P(k + 3 + i * 0.5) * 1.5)}}>{t}</div>
          ))}
        </div>
      </div>
      <div style={{position: 'absolute', right: 90, bottom: 74, padding: '6px 24px 9px', borderRadius: 999, ...glassDark, border: '2px solid #ffe6a3',
                   color: '#ffe6a3', fontSize: 34, fontWeight: 800, letterSpacing: 2, transform: `scale(${P(k + 3.5)})`, opacity: clamp(P(k + 3.5) * 1.5)}}>
        合集 · {TL.collection}
      </div>
    </AbsoluteFill>
  );
}

/** Simulated comment layer; lanes, sizes and colours come from timeline.py. */
export function Danmaku() {
  const f = useCurrentFrame(), t = f / TL.fps;
  return (
    <>
      {TL.danmaku.map((d, i) => {
        const dt = t - d.t;
        if (dt < 0 || dt >= d.dur) return null;
        return (
          <div key={i} style={{position: 'absolute', left: W - ((W + d.w) * dt) / d.dur, top: d.y, fontSize: d.size, color: d.color, whiteSpace: 'nowrap',
                               fontFamily: '"SimHei", "Microsoft YaHei", sans-serif', fontWeight: 400, lineHeight: 1.2, letterSpacing: 1,
                               WebkitTextStroke: `${d.size * 0.075}px rgba(0,0,0,.9)`, paintOrder: 'stroke fill', textShadow: '0 0 3px rgba(0,0,0,.5)'}}>{d.text}</div>
        );
      })}
    </>
  );
}

/** Radial speed lines behind a hit (slam shots), fading in a fraction of a beat. */
export function SpeedLines({beat, x = 960, y = 520, dur = 0.45, n = 40, color = 'rgba(255,255,255,.85)', r0 = 300}) {
  const f = useCurrentFrame(), b = beatAt(f);
  if (b < beat || b >= beat + dur) return null;
  const t = (b - beat) / dur, k = Math.min(1, t * 5) * (1 - Math.max(0, t - 0.55) / 0.45);
  return (
    <svg width={W} height={H} style={{position: 'absolute', inset: 0, opacity: k}}>
      {Array.from({length: n}, (_, i) => {
        const a = (i / n) * Math.PI * 2 + rnd(i + beat) * 0.12, w = 3 + rnd(i + 50) * 10;
        return <polygon key={i} fill={color}
                        points={`${x + Math.cos(a - 0.004) * r0},${y + Math.sin(a - 0.004) * r0} ${x + Math.cos(a + 0.004) * r0},${y + Math.sin(a + 0.004) * r0} ${x + Math.cos(a) * 1900},${y + Math.sin(a) * 1900}`} />;
      })}
    </svg>
  );
}

export {on, easeOut2, easeIn2};
