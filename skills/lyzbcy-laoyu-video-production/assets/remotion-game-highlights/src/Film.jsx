// 「偷了两头熊」— 金铲铲 game highlight. A mute pantomime cut to the song's beats: footage layer (virtual camera),
// simulated danmaku, design layer (stickers, glass, stamps, finger interaction) and the channel ribbon.
import React from 'react';
import {AbsoluteFill, Img, staticFile, useCurrentFrame, Easing} from 'remotion';
import {
  TL, W, H, beatAt, prog, pop, project, cameraFor, wobble, lerp, frameAt, FONT,
} from './lib';
import {
  Shot, Still, Lens, Glass, Bi, Sticker, Stamp, Burst, Bubble, Sparkles, SpeedLines, Flash, Vignette, Ribbon, Danmaku,
  Hand, Dot, Confetti, glassStyle,
} from './parts';

// Landmarks in content pixels (verified frames, see timeline.py).
const C = {
  badge: [1745, 320], stars: [2025, 113], name: [1970, 185],
  cardLBox: [650, 177, 1064, 507], cardR: [1353, 342],
  bear1: [1241, 420], ourBear: [1228, 497], statue: [1299, 390], timer: [1477, 27],
};
const cam = (f, keys, ease = Easing.inOut(Easing.cubic)) => cameraFor(keys, f, ease);
// Camera paths per shot: [beat, cx, cy, zoom].
const KEYS = {
  hook: [[0, 1500, 470, 1.0], [3, 1560, 440, 1.15]],
  panel: [[3, 1950, 205, 1.75], [7, 1950, 185, 1.9]],
  fightA: [[7, 1150, 520, 1.35], [9, 1170, 500, 1.55]],
  fightB: [[9, 1170, 520, 1.25], [11, 1170, 520, 1.5]],
  fightC: [[11, 1170, 520, 1.1], [13, 1170, 520, 1.3]],
  prompt1: [[13, 1123, 340, 1.0], [15, 857, 342, 1.75]],
  arrive1: [[20, 1170, 572, 1.0], [20.6, 1241, 420, 1.9], [22, 1241, 420, 2.05]],
  splitOurs: [[22, 1228, 497, 1.9]], splitTheirs: [[22, 1200, 277, 1.9]],
  bvb: [[23, 1150, 500, 1.35], [26, 1180, 480, 1.5]],
  overtime: [[26, 1300, 400, 1.05], [29, 1300, 380, 1.15]],
  prompt2: [[29, 1123, 340, 1.0], [30.5, 1300, 340, 1.5]],
  pick2: [[30.5, 1300, 340, 1.6], [32, 1365, 340, 1.8]],
  arrive2: [[32, 1170, 572, 1.0], [32.7, 1228, 497, 1.75], [36, 1228, 497, 1.9]],
  statue: [[36, 1299, 390, 1.7], [39, 1299, 390, 1.85]],
  ko: [[39, 1299, 390, 1.85]],
  win: [[45, 934, 520, 1.2], [47, 934, 600, 1.7], [49, 934, 600, 1.75]],
};

/** Scale bump that peaks on every beat in `beats`. */
function bump(frame, beats, amount = 0.06) {
  const b = beatAt(frame);
  let s = 0;
  for (const k of beats) if (b >= k) s = Math.max(s, 1 - (b - k) / 0.3);
  return amount * s;
}

const HITS = [23.0, 23.6, 24.3, 25.0, 25.6];
const SLAMS = [12.4, 19.0, 27.5, 30.5, 34.0];

function Footage() {
  const frame = useCurrentFrame();
  const b = beatAt(frame);
  let dx = 0, rot = 0;
  for (const k of SLAMS) dx += wobble(frame, k, 22, 0.22);
  // Finger shakes: the whole picture follows the thumb, then the KO replay lands.
  TL.shakes.forEach((s, i) => {
    const d = b - s;
    if (d >= 0 && d < 0.8) {
      const k = Math.sin((d / 0.45) * Math.PI * 2) * (1 - d / 0.8);
      dx += (i % 2 ? 1 : -1) * 120 * k;
      rot += (i % 2 ? 1 : -1) * 3 * k;
    }
  });
  const zoom = 1 + Math.abs(rot) * 0.02 + Math.min(0.03, Math.abs(dx) / 3000);
  const withBump = (c, amt) => ({...c, z: c.z * (1 + amt)});
  return (
    <AbsoluteFill style={{background: '#000', transform: `translateX(${dx}px) rotate(${rot}deg) scale(${zoom})`}}>
      <Shot id="scout_wide" at={0} beats={3} cam={(f) => cam(f, KEYS.hook)} />
      <Shot id="scout_panel" at={3} beats={4} cam={(f) => cam(f, KEYS.panel)} />
      <Shot id="fight_a" at={7} beats={2} cam={(f) => withBump(cam(f, KEYS.fightA), bump(f, [7.6, 8.0], 0.1))} />
      <Shot id="fight_b" at={9} beats={2} cam={(f) => withBump(cam(f, KEYS.fightB), bump(f, [9.45, 10.0], 0.1))} />
      <Shot id="fight_c" at={11} beats={2} cam={(f) => cam(f, KEYS.fightC)} />
      <Shot id="prompt1" at={13} beats={2} cam={(f) => cam(f, KEYS.prompt1)} />
      <Still src="stills/prompt_still.png" at={15} beats={5} cam={{cx: 857, cy: 342, z: 1.75}} blur={14} dim={0.3} />
      <Shot id="arrive1" at={20} beats={2} cam={(f) => cam(f, KEYS.arrive1)} />
      <div style={{position: 'absolute', inset: 0, clipPath: 'inset(0 50% 0 0)'}}>
        <Shot id="ours_plan" at={22} beats={1} cam={(f) => cam(f, KEYS.splitOurs)} style={{transform: 'translateX(-480px)'}} name="ours" />
      </div>
      <div style={{position: 'absolute', inset: 0, clipPath: 'inset(0 0 0 50%)'}}>
        <Shot id="theirs_fire" at={22} beats={1} cam={(f) => cam(f, KEYS.splitTheirs)} style={{transform: 'translateX(480px)'}} name="theirs" />
      </div>
      <Shot id="bvb_a" at={23} beats={3} cam={(f) => withBump(cam(f, KEYS.bvb), bump(f, HITS, 0.07))} />
      <Shot id="overtime" at={26} beats={3} cam={(f) => cam(f, KEYS.overtime)} />
      <Shot id="prompt2" at={29} beats={1.5} cam={(f) => cam(f, KEYS.prompt2)} />
      <Shot id="pick2" at={30.5} beats={1.5} cam={(f) => cam(f, KEYS.pick2)} />
      <Shot id="arrive2" at={32} beats={4} cam={(f) => cam(f, KEYS.arrive2)} />
      <Shot id="statue" at={36} beats={3} cam={(f) => cam(f, KEYS.statue)} />
      {TL.shakes.map((s, i) => (
        // startFrom skips most of the tremble so the shatter lands on the beat's impact sound
        <Shot key={i} id="ko" at={s} beats={1.5} frames={41} startFrom={5} cam={(f) => cam(f, KEYS.ko)} name={`ko${i + 1}`} />
      ))}
      <Shot id="win" at={45} beats={4} cam={(f) => cam(f, KEYS.win)} />
      <Still src="stills/result.png" at={49} beats={10} cam={{cx: 934, cy: 560, z: 1.5}} blur={24} dim={0.55} />
    </AbsoluteFill>
  );
}

const centered = (children) => <div style={{position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>{children}</div>;

/** Rounded outline snapped around a content-pixel box. */
function Box({at, cam, keys, box, color = '#FFD400', out}) {
  const frame = useCurrentFrame();
  if (frame < frameAt(at) || (out && beatAt(frame) >= out)) return null;
  const p = pop(frame, at, {damping: 10, stiffness: 220});
  const [x0, y0] = project(cam(frame, keys), box[0], box[1]);
  const [x1, y1] = project(cam(frame, keys), box[2], box[3]);
  return (
    <div style={{position: 'absolute', left: x0 - 14, top: y0 - 14, width: x1 - x0 + 28, height: y1 - y0 + 28, borderRadius: 30,
                 border: `8px solid ${color}`, boxShadow: '0 0 0 5px rgba(17,17,17,.85), 0 0 34px rgba(255,212,0,.9)',
                 transform: `scale(${1.5 - 0.5 * p})`, opacity: Math.min(1, p * 2)}} />
  );
}

/** Expanding ring at an impact point. */
function Impact({at, x, y, color = '#fff'}) {
  const frame = useCurrentFrame();
  const t = prog(frame, at, at + 0.4);
  if (t <= 0 || t >= 1) return null;
  return <div style={{position: 'absolute', left: x, top: y, width: 30, height: 30, borderRadius: '50%', border: `10px solid ${color}`,
                      transform: `translate(-50%,-50%) scale(${1 + t * 9})`, opacity: 1 - t}} />;
}

/** Glove hand that flies in and presses (x, y) exactly on beat `at`. */
function Slam({at, x, y, hold = 0.45, size = 210}) {
  const frame = useCurrentFrame();
  const b = beatAt(frame);
  if (b < at - 0.35 || b > at + hold + 0.4) return null;
  const e = Easing.in(Easing.cubic)(prog(frame, at - 0.35, at));
  const press = b >= at && b < at + hold ? 1 : 0;
  const out = Easing.in(Easing.quad)(prog(frame, at + hold, at + hold + 0.4));
  return (
    <Hand x={x + 260 * (1 - e) + 340 * out} y={y + 430 * (1 - e) + 480 * out} h={size}
          rot={30 * (1 - e) + 40 * out} scale={(1 + 0.3 * (1 - e)) * (1 - 0.1 * press)} />
  );
}

/** Counter badge (top centre) whose number bumps on every beat in `bumps`. */
function Counter({at, zh, en, bumps, out, tint = 'rgba(255,212,0,.28)'}) {
  const frame = useCurrentFrame();
  if (frame < frameAt(at) || (out && beatAt(frame) >= out)) return null;
  const s = 1 + bump(frame, bumps, 0.22);
  return (
    <Glass at={at} x={W / 2} y={150} w={560} h={126} slide={-80} style={{background: `linear-gradient(135deg, ${tint}, rgba(255,255,255,.08))`}}>
      <div style={{position: 'absolute', inset: 0, transform: `scale(${s})`}}>{centered(<Bi zh={zh} en={en} size={56} color="#fff" enColor="#FFE680" />)}</div>
    </Glass>
  );
}

/** Framed close-up card for the "three bears" line-up. */
function Inset({at, out, x, y, s, img, zh, en, tint}) {
  const frame = useCurrentFrame();
  const b = beatAt(frame);
  if (frame < frameAt(at) || (out && b >= out)) return null;
  const p = pop(frame, at, {damping: 11, stiffness: 200});
  const tremor = b > 35 ? Math.sin(b * 90) * 4 : 0;
  return (
    <div style={{position: 'absolute', left: x - s / 2, top: y - s / 2, width: s, height: s, borderRadius: 30, overflow: 'hidden',
                 border: '5px solid #fff', boxShadow: '0 20px 40px rgba(0,0,0,.5), 0 0 0 4px rgba(17,17,17,.85)',
                 transform: `scale(${p}) translateX(${tremor}px) rotate(${(1 - p) * 20}deg)`}}>
      <Img src={staticFile(img)} style={{width: '100%', height: '100%'}} />
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, padding: '26px 0 12px', textAlign: 'center',
                   background: 'linear-gradient(0deg, rgba(0,0,0,.82), rgba(0,0,0,0))'}}>
        <Bi zh={zh} en={en} size={40} color={tint} gap={0} />
      </div>
    </div>
  );
}

/** The augment card flies in, its rule is spelled out, and a stamp sells the idea (beats 14-20). */
function CardReveal({b, frame}) {
  if (b < 14.0 || b >= 20) return null;
  const fly = Easing.out(Easing.cubic)(prog(frame, 14.0, 14.4));
  const wob = b >= 16 ? Math.sin((b - 16) * Math.PI * 3) * Math.exp(-(b - 16) * 2) * 5 : 0;
  const pressed = b >= 19.0 && b < 19.45 ? 0.93 : 1;
  const x = lerp(2100, 470, fly), rot = lerp(-70, wob, fly);
  const rule = pop(frame, 14.7);
  return (
    <>
      <div style={{position: 'absolute', left: x - 245, top: 180, width: 490, height: 760, transform: `rotate(${rot}deg) scale(${lerp(0.5, 1, fly) * pressed})`}}>
        <div style={{position: 'absolute', inset: -60, borderRadius: '50%', background: 'radial-gradient(circle, rgba(143,227,255,.45), rgba(143,227,255,0) 70%)'}} />
        <Img src={staticFile('stills/card.png')} style={{width: '100%', height: '100%', filter: 'drop-shadow(0 24px 30px rgba(0,0,0,.6))'}} />
        {b >= 19.1 ? (
          <div style={{position: 'absolute', right: -30, top: -30, width: 110, height: 110, borderRadius: '50%', background: '#FFD400', border: '6px solid #111',
                       display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `scale(${pop(frame, 19.1, {damping: 8, stiffness: 260})}) rotate(-12deg)`}}>
            <svg width="60" height="60" viewBox="0 0 60 60"><path d="M10 32 L25 46 L52 14" fill="none" stroke="#111" strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </div>
        ) : null}
      </div>
      <Sparkles at={15.0} x={470} y={560} n={16} spread={300} dur={0.8} />
      <div style={{position: 'absolute', left: 800, top: 230, width: 860, opacity: Math.min(1, rule * 1.5), transform: `translateY(${80 * (1 - rule)}px) scale(${0.7 + 0.3 * rule}) rotate(1.5deg)`, ...glassStyle(36)}}>
        <div style={{padding: '34px 44px 38px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16}}>
          <Bi zh="败者的智慧" en="Underdog's Wisdom" size={66} color="#fff" enColor="#E7A6FF" />
          <div style={{height: 4, width: 220, borderRadius: 2, background: 'linear-gradient(90deg, rgba(255,255,255,0), #fff, rgba(255,255,255,0))'}} />
          <Bi zh="前 2 次输给玩家" size={50} color="#FFE680" />
          <Bi zh="拿走对面最强的单位" en="Lose twice → take their strongest unit" size={50} color="#FFE680" enColor="#fff" gap={8} zhWeight={700} />
        </div>
      </div>
      <Sticker name="idea" x={250} y={330} h={280} at={14.1} rot={-8} exit={19} slide={-60} />
      <Sticker name="smug_boy" x={1650} y={830} h={600} at={16.0} rot={5} exit={19} slide={160} />
      <Sticker name="pirate" x={1250} y={880} h={320} at={17.0} rot={-6} exit={19} slide={140} />
      <Stamp at={17.0} x={700} y={150} zh="偷！" en="Steal" size={120} rot={-14} color="#FFD400" hold={2.0} box={false} />
    </>
  );
}

function Design() {
  const frame = useCurrentFrame();
  const b = beatAt(frame);
  const [badgeX, badgeY] = project(cam(frame, KEYS.hook), ...C.badge);
  const [starX, starY] = project(cam(frame, KEYS.panel), ...C.stars);
  const [timerX, timerY] = project(cam(frame, KEYS.overtime), ...C.timer);
  const tick = Math.max(...[26.0, 26.5, 27.0].map((k) => (b >= k ? 1 - (b - k) / 0.2 : 0)));
  const [bearX, bearY] = project(cam(frame, KEYS.arrive2), ...C.ourBear);
  const [pickX, pickY] = project(cam(frame, KEYS.pick2), ...C.cardR);
  const shakeNo = TL.shakes.filter((s) => b >= s + 0.75).length;
  // Thumb: demo swing in the tutorial, then it drives every shake (dot sits bottom-right: right-thumb friendly).
  const dot = [1560, 800];
  let thumbX = dot[0];
  if (b >= 36.5 && b < 38.6) thumbX = dot[0] + Math.sin((b - 36.5) * Math.PI * 2 * 1.5) * 95;
  TL.shakes.forEach((s, i) => {
    const d = b - s;
    if (d >= 0 && d < 0.8) thumbX = dot[0] + (i % 2 ? 1 : -1) * 95 * Math.sin((d / 0.45) * Math.PI * 2) * (1 - d / 0.8);
  });
  const line = (k) => ({opacity: prog(frame, k, k + 0.15), transform: `translateY(${40 * (1 - pop(frame, k))}px) scale(${0.8 + 0.2 * pop(frame, k)})`});
  return (
    <AbsoluteFill style={{fontFamily: FONT, overflow: 'hidden'}}>
      {b >= 33 && b < 36 ? <AbsoluteFill style={{background: 'rgba(6,6,16,.42)'}} /> : null}

      {/* S1 hook: the opponent calls it */}
      <Flash beats={[0]} peak={0.5} />
      <Bubble at={0.5} x={badgeX - 60} y={badgeY - 34} w={600} zh="这局，我要拿第一" en="I'm taking first this game" tx={60} hold={2.2} />
      <Sticker name="stun" x={330} y={640} h={320} at={0.9} rot={-6} exit={3} slide={120} />
      <Lens at={1.5} out={3} x={badgeX + 90} y={badgeY + 60} r={150} target={C.badge} z={2.6} clip="scout_wide" clipAt={0} slide={-120} glow="rgba(255,212,0,.45)" />
      <Glass at={2.0} out={3} x={badgeX + 90} y={badgeY + 290} w={520} h={120}>
        {centered(<Bi zh="挑战：夺得第1" en="Challenge: take #1" size={42} color="#FFD400" enColor="#fff" />)}
      </Glass>

      {/* S2 scout: a 3-star Tibbers */}
      <Sticker name="peek" x={250} y={880} h={210} at={3.0} rot={-4} slide={140} exit={7} />
      <Sticker name="shock" x={310} y={470} h={340} at={3.45} rot={-8} exit={7} slide={-60} />
      <Lens at={3.6} out={7} x={starX} y={starY} r={125} target={C.stars} z={4.2} clip="scout_panel" clipAt={3} slide={-120} glow="rgba(255,77,61,.5)" />
      <Glass at={3.6} out={7} x={W / 2} y={960} w={760} h={150}>
        {centered(<Bi zh="三星提伯斯！？" en="3-star Tibbers?!" size={60} color="#fff" enColor="#FFB3D1" />)}
      </Glass>
      <Vignette at={4.6} out={7} color="rgba(255,30,30,.6)" />
      <Sticker name="doom" x={1700} y={800} h={290} at={4.9} rot={6} exit={7} />

      {/* S3 we lose */}
      <SpeedLines at={7.0} x={960} y={480} />
      <SpeedLines at={9.0} x={960} y={480} />
      <Flash beats={[7.6, 8.0, 9.45, 10.0, 11.6]} peak={0.5} />
      <Burst at={7.6} x={930} y={440} zh="砰！" en="BAM" size={150} rot={-8} />
      <Burst at={9.45} x={1090} y={560} zh="轰！" en="BOOM" size={190} rot={10} color="#FF8A3D" />
      <Burst at={10.0} x={800} y={500} zh="啪！" en="POW" size={140} rot={-14} />
      <Sticker name="giveup" x={1700} y={760} h={290} at={11.0} rot={8} exit={13} />
      <Sticker name="sob" x={300} y={840} h={360} at={12.6} rot={-5} exit={13} />
      <Stamp at={12.4} x={960} y={500} zh="败" en="LOSE" size={230} rot={-12} hold={0.6} />

      {/* S4 the card that changes everything */}
      <Box at={13.5} cam={cam} keys={KEYS.prompt1} box={C.cardLBox} out={15} />
      <CardReveal b={b} frame={frame} />
      <Slam at={19.0} x={470} y={520} />
      <Impact at={19.0} x={470} y={540} color="#FFD400" />
      <Flash beats={[19.0]} peak={0.6} />

      {/* S5 first bear */}
      <Sparkles at={20.05} x={960} y={520} n={16} spread={300} dur={0.8} />
      <Counter at={20.1} zh="偷熊 ×1" en="Bear stolen ×1" bumps={[20.1, 21.2]} out={22} />
      <Sticker name="giggle" x={1670} y={870} h={300} at={20.5} rot={8} exit={22} />

      {/* S6 bear vs bear */}
      <Burst at={22.0} x={W / 2} y={540} zh="VS" size={170} hold={0.9} color="#FF4D3D" />
      <Glass at={22.05} out={23} x={480} y={190} w={400} h={110} style={{background: 'linear-gradient(135deg, rgba(62,193,243,.4), rgba(255,255,255,.1))'}}>
        {centered(<Bi zh="我的熊" en="My bear" size={48} />)}
      </Glass>
      <Glass at={22.15} out={23} x={1440} y={190} w={400} h={110} style={{background: 'linear-gradient(135deg, rgba(255,77,61,.4), rgba(255,255,255,.1))'}}>
        {centered(<Bi zh="他的熊" en="His bear" size={48} />)}
      </Glass>
      <Flash beats={HITS} peak={0.35} />
      <Burst at={23.0} x={860} y={470} zh="砰！" en="BAM" size={140} rot={-10} />
      <Burst at={23.6} x={1080} y={600} zh="嘭！" size={150} rot={12} color="#FF8A3D" />
      <Burst at={24.3} x={960} y={430} zh="铛！" en="CLANG" size={130} rot={-4} color="#9FE8FF" />
      <Burst at={25.0} x={1010} y={560} zh="咚！" size={150} rot={8} />
      <Burst at={25.6} x={880} y={520} zh="啪！" en="POW" size={140} rot={-12} />
      <Lens at={26.0} out={29} x={timerX} y={timerY} r={150} target={C.timer} z={3.4} clip="overtime" clipAt={26}
            ring={b >= 27.5 ? '#FF4D3D' : '#fff'} slide={-160} glow={b >= 27.2 ? 'rgba(255,60,60,.6)' : 'rgba(255,212,0,.35)'}>
        <div style={{position: 'absolute', inset: 0, borderRadius: '50%', boxShadow: `inset 0 0 60px rgba(255,0,0,${tick * 0.5})`}} />
      </Lens>
      <Glass at={26.0} out={29} x={timerX} y={timerY + 280} w={460} h={118}>
        {centered(<Bi zh="加时！" en="Overtime" size={50} color="#FFD400" enColor="#fff" />)}
      </Glass>
      <Sticker name="what" x={1700} y={700} h={360} at={27.9} rot={6} exit={29} />
      <Stamp at={27.5} x={720} y={520} zh="平局" en="DRAW" size={210} rot={-10} hold={1.5} />
      <Flash beats={[27.5]} peak={0.7} />
      <Glass at={27.7} out={29.7} x={560} y={850} w={400} h={150} rot={-4} style={{background: 'linear-gradient(135deg, rgba(255,77,61,.45), rgba(255,255,255,.1))'}}>
        {centered(<Bi zh="他 45 → 31" en="Him −14" size={50} enColor="#FFB3B3" />)}
      </Glass>
      <Glass at={27.85} out={29.7} x={1360} y={850} w={400} h={150} rot={4} style={{background: 'linear-gradient(135deg, rgba(62,193,243,.45), rgba(255,255,255,.1))'}}>
        {centered(<Bi zh="我 45 → 28" en="Me −17" size={50} enColor="#B3E9FF" />)}
      </Glass>

      {/* S7 draw counts as a loss: steal again */}
      <Glass at={29.3} out={30.3} x={W / 2} y={960} w={860} h={150}>
        {centered(<Bi zh="平局也算输？" en="A draw counts as a loss?" size={58} />)}
      </Glass>
      <Sticker name="question_hd" x={1730} y={720} h={400} at={29.5} rot={6} exit={30.5} />
      <Sticker name="idea" x={1720} y={250} h={240} at={30.2} rot={-10} exit={32} slide={-50} />
      <Slam at={30.5} x={pickX + 40} y={pickY + 20} />
      <Impact at={30.5} x={pickX + 40} y={pickY + 40} color="#fff" />
      <Flash beats={[30.5]} peak={0.55} />
      <Sparkles at={32.05} x={bearX} y={bearY} n={18} spread={320} dur={0.8} seed={2} />
      <Counter at={32.1} zh={`偷熊 ×${b >= 32.4 ? 2 : 1}`} en={`Bear stolen ×${b >= 32.4 ? 2 : 1}`} bumps={[32.4]} out={33} tint="rgba(62,193,243,.3)" />
      <Sticker name="ecstasy" x={1700} y={870} h={300} at={32.7} rot={8} exit={33} />

      {/* S8 three bears */}
      <Inset at={33.0} out={36} x={400} y={560} s={380} img="stills/theirs_bear.png" zh="对面的" en="His" tint="#FFB3B3" />
      <Inset at={33.25} out={36} x={960} y={560} s={380} img="stills/ours_bear1.png" zh="偷的 ①" en="Stolen #1" tint="#FFE680" />
      <Inset at={33.5} out={36} x={1520} y={560} s={380} img="stills/ours_bear2.png" zh="偷的 ②" en="Stolen #2" tint="#B3E9FF" />
      {b >= 34 && b < 36 ? (
        <div style={{position: 'absolute', left: 0, right: 0, top: 150, textAlign: 'center', transform: `scale(${pop(frame, 34.0, {damping: 9, stiffness: 220})}) rotate(-3deg)`}}>
          <Bi zh="三熊！" en="3 bears" size={150} color="#FFD400" enColor="#fff" />
        </div>
      ) : null}
      <Vignette at={35.0} out={36.0} color="rgba(120,0,0,.7)" />

      {/* S9 thumb tutorial + shakes */}
      {b >= 36 && b < 45 ? (
        <>
          <Dot x={dot[0]} y={dot[1]} pulse={b >= 36.5 && b < 38.6 ? Math.abs(Math.sin((b - 36.5) * Math.PI * 3)) : 0} />
          <Glass at={36.0} x={660} y={880} w={900} h={170}>
            <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
              <Bi zh="👈 按住圆点 · 左右摇 👉" en="Hold the dot · shake it" size={50} enColor="#FFE680" />
            </div>
          </Glass>
          {['3', '2', '1'].map((n, i) => {
            const ats = [38.0, 38.5, 38.75], next = [38.5, 38.75, 39.0];
            if (b < ats[i] || b >= next[i]) return null;
            return (
              <div key={n} style={{position: 'absolute', left: 960, top: 300, transform: `translate(-50%,-50%) scale(${1.6 - 0.6 * pop(frame, ats[i], {damping: 10, stiffness: 260})}) rotate(${i % 2 ? 8 : -8}deg)`}}>
                <div style={{fontFamily: FONT, fontWeight: 900, fontSize: 210, color: '#FFD400', WebkitTextStroke: '16px #111', paintOrder: 'stroke fill', lineHeight: 1}}>{n}</div>
              </div>
            );
          })}
          <Hand x={thumbX} y={dot[1] - 26} h={200} rot={thumbX > dot[0] ? 10 : thumbX < dot[0] ? -10 : 0} />
        </>
      ) : null}
      {TL.shakes.map((s, i) => (
        <React.Fragment key={i}>
          <SpeedLines at={s + 0.75} x={960} y={540} dur={0.4} />
          <Flash beats={[s + 0.75]} peak={0.6} />
          <Burst at={s + 0.8} x={960 + (i % 2 ? 60 : -60)} y={430} zh={['碎！', '嘭！', '啪！', 'KO!'][i]} en={i === 3 ? 'KO' : undefined} size={170} rot={i % 2 ? 14 : -14} hold={0.6} />
        </React.Fragment>
      ))}
      {shakeNo > 0 && b < 45 ? (
        <div style={{position: 'absolute', left: 960, top: 150, transform: `translate(-50%,-50%) rotate(${shakeNo % 2 ? 6 : -6}deg) scale(${1 + bump(frame, TL.shakes.map((s) => s + 0.75), 0.3)})`}}>
          <div style={{padding: '10px 40px', borderRadius: 30, background: '#FFD400', border: '6px solid #111', boxShadow: '0 14px 30px rgba(0,0,0,.45)'}}>
            <span style={{fontFamily: FONT, fontWeight: 900, fontSize: 84, color: '#111', lineHeight: 1}}>×{shakeNo}</span>
          </div>
        </div>
      ) : null}

      {/* S10 first place, delivered */}
      <Confetti at={45.0} dur={3.6} />
      <Flash beats={[45.0]} color="#FFE680" peak={0.7} decay={0.2} />
      <Stamp at={45.4} x={1560} y={230} zh="第1名" en="Champion" size={120} rot={10} color="#FFD400" hold={3.4} />
      <Sticker name="crown" x={300} y={800} h={340} at={45.5} rot={-8} exit={49} slide={120} />
      <Sticker name="hero" x={1660} y={850} h={330} at={45.75} rot={8} exit={49} slide={120} />
      <Sticker name="starry" x={300} y={380} h={250} at={47.0} rot={-6} exit={49} slide={-80} />
      <Glass at={46.3} out={49} x={W / 2} y={950} w={980} h={150}>
        {centered(<Bi zh="他想拿的第一，归我了" en="His first place? Mine now." size={56} enColor="#FFE680" />)}
      </Glass>
      <Sparkles at={48.0} x={960} y={540} n={18} spread={380} dur={0.9} seed={5} />

      {/* Outro: who made this and where to get the tool */}
      {b >= 49 ? <AbsoluteFill style={{background: `rgba(5,5,14,${0.35 * prog(frame, 49, 49.5)})`}} /> : null}
      <Glass at={49.0} x={W / 2} y={540} w={1240} h={640} radius={44}>
        <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 44, padding: '40px 60px'}}>
          <div style={{textAlign: 'center', ...line(49.0)}}>
            <Bi zh={`本视频由 ${TL.editor} 自动剪辑与发布`} en={`Auto-edited & published by ${TL.editor}`} size={50} color="#fff" enColor="#BFE9FF" />
          </div>
          <div style={{textAlign: 'center', ...line(51.0)}}>
            <Bi zh="主页粉丝群 · 免费领自动剪辑工具" en="Free auto-edit tool → fan group on my profile" size={56} color="#FFD400" enColor="#fff" />
          </div>
          <div style={{textAlign: 'center', ...line(53.5)}}>
            <Bi zh="评论「教程」看完整教程" en={'Comment "教程" for the full tutorial'} size={62} color="#fff" enColor="#BFE9FF" />
          </div>
        </div>
      </Glass>
      <Sticker name="letter" x={250} y={760} h={320} at={53.5} rot={-8} slide={200} />
      <Sticker name="cheer" x={1690} y={760} h={320} at={54.0} rot={8} slide={200} flip />
      <Sticker name="ecstasy" x={960} y={985} h={190} at={57.5} rot={0} slide={120} bob={false} />
      <AbsoluteFill style={{background: '#000', opacity: prog(frame, 58.4, 59), pointerEvents: 'none'}} />
    </AbsoluteFill>
  );
}

export function Film() {
  return (
    <AbsoluteFill style={{background: '#000'}}>
      <Footage />
      <Danmaku />
      <Design />
      <Ribbon text={TL.channel} />
    </AbsoluteFill>
  );
}
