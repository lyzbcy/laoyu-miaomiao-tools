import React from 'react';
import {AbsoluteFill, Sequence, useCurrentFrame} from 'remotion';
import {TL, W, H, beatAt, frameAt, prog, decay} from './lib';
import {
  ShotBody, Box, Ring, Emoji, Apple, Sticker, Label, Stamp, Burst, Detail, CardImg, Faceoff, Heart, Counter, Confetti, Endcard,
  Danmaku, SpeedLines, on,
} from './parts';
import {GripGuide, PushFootage} from './grip';
import {CornerWrap} from './corner';
import {Lyrics} from './lyrics';

// Events that must follow the game picture (and the camera) live inside the moving world.
const IN_WORLD = (e) => e.kind === 'box' || e.kind === 'ring' || e.kind === 'apple' || (e.kind === 'emoji' && e.on);

/** Shake and punch events that are running move the whole picture together, so nothing slides off the frame. */
function worldTransform(f) {
  const b = beatAt(f);
  let dx = 0, dy = 0, rot = 0, zoom = 0, amp = 0;
  for (const e of TL.events) {
    if (b < e.beat || b >= e.out) continue;
    const k = 1 - (b - e.beat) / (e.out - e.beat);
    if (e.kind === 'shake') {
      const t = (b - e.beat) / (e.out - e.beat), q = k * k;
      dx += Math.sin(t * 31) * e.amp * q;
      dy += Math.cos(t * 43) * e.amp * 0.6 * q;
      rot += Math.sin(t * 23) * e.amp * 0.09 * q;
      amp = Math.max(amp, e.amp * q);
    } else if (e.kind === 'punch') {
      zoom += e.amount * k;
    }
  }
  return {transform: `translate(${dx.toFixed(2)}px, ${dy.toFixed(2)}px) rotate(${rot.toFixed(3)}deg) scale(${(1 + zoom + amp * 0.004).toFixed(4)})`};
}

function InWorld({e, f, shot}) {
  switch (e.kind) {
    case 'box': return <Box e={e} f={f} shot={shot} />;
    case 'ring': return <Ring e={e} f={f} shot={shot} />;
    case 'apple': return <Apple e={e} f={f} shot={shot} />;
    default: return <Emoji e={e} f={f} shot={shot} />;
  }
}

export function Film() {
  const f = useCurrentFrame();
  // A hit shot starts `pre` frames before its beat, so the frame of the impact is the frame of the beat.
  const shot = TL.shots.findLast((s) => f >= s.start - s.pre && f < s.end) || null;
  const inGrip = f >= TL.grip.start && f < TL.grip.end;
  const world = (
    <AbsoluteFill style={{overflow: 'hidden', ...worldTransform(f)}}>
      {shot ? (
        <Sequence from={shot.start - shot.pre} durationInFrames={shot.end - shot.start + shot.pre} name={shot.id}>
          <ShotBody shot={shot} />
        </Sequence>
      ) : null}
      {shot ? TL.events.map((e) => (on(f, e) && IN_WORLD(e) ? <InWorld key={e.id} e={e} f={f} shot={shot} /> : null)) : null}
      {shot && shot.tag === 'slam' ? <SpeedLines beat={shot.b0} /> : null}
    </AbsoluteFill>
  );
  const overlay = (e) => {
    switch (e.kind) {
      case 'sticker': return <Sticker e={e} f={f} />;
      case 'emoji': return <Emoji e={e} f={f} />;
      case 'label': return <Label e={e} f={f} />;
      case 'stamp': return <Stamp e={e} f={f} />;
      case 'burst': return <Burst e={e} f={f} />;
      case 'detail': return <Detail e={e} f={f} />;
      case 'cardimg': return <CardImg e={e} f={f} />;
      case 'faceoff': return <Faceoff e={e} f={f} />;
      case 'heart': return <Heart e={e} f={f} />;
      case 'counter': return <Counter e={e} f={f} />;
      case 'confetti': return <Confetti e={e} f={f} />;
      case 'endcard': return <Endcard e={e} f={f} />;
      case 'flash': return <AbsoluteFill style={{background: e.color, opacity: e.peak * decay(f, e.beat, e.out), pointerEvents: 'none'}} />;
      default: return null;                                   // shake, punch (the world transform), tick (the counter)
    }
  };
  const endcard = TL.events.find((e) => e.kind === 'endcard');
  // the comments leave with the picture while the end card comes in: the end card is read, not watched
  const comments = endcard ? 1 - prog(f, frameAt(endcard.beat), frameAt(endcard.beat + 1)) : 1;
  return (
    <AbsoluteFill style={{background: '#0b0d14', overflow: 'hidden'}}>
      {inGrip ? <PushFootage cue={TL.grip} poster={`stills/${TL.grip.poster}.png`}>{world}</PushFootage> : world}
      {TL.events.map((e) => (on(f, e) && !IN_WORLD(e) ? <React.Fragment key={e.id}>{overlay(e)}</React.Fragment> : null))}
      <GripGuide cue={TL.grip} />
      <AbsoluteFill style={{opacity: comments, pointerEvents: 'none'}}><Danmaku /></AbsoluteFill>
      <Lyrics />
      <CornerWrap />
      <AbsoluteFill style={{background: '#000', opacity: prog(f, TL.endBeat - 0.5, TL.endBeat + 0.3), pointerEvents: 'none'}} />
    </AbsoluteFill>
  );
}
