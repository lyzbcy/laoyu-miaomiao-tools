// The sing-along caption: one line of the song at the bottom, its units (Chinese characters, or the words of an
// English line) coming in on the beats they are sung, and the other language underneath, phrase by phrase.
// The words and the beats come from timeline.py (lyrics in the generated timeline): units with the phrase each one
// belongs to, the beat of every unit, en with as many phrases, key = the units that are stressed, emoji = a glyph that
// pops over a unit on its beat, out = when the line leaves. Without lyrics in the timeline this draws nothing.
import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {TL, W, H, FONT, FONT_EN, beatAt, frameAt, prog, pop, decay, clamp, rnd, lerp, easeOut} from './lib';
import {EMOJI_FONT, glassDark} from './parts';

const SIZE = 66;                                   // a Chinese character, in px
const BIG = 1.3;                                   // a stressed one
const TRACK = 6, WORD = 16, SPACE = 30;            // between characters, between words, between phrases
const PAD = 40, BOTTOM = 46, MAX_W = 1050;         // the bar's padding, its distance from the bottom edge, the room between the sticker corners
const ROW = 90, EN = 34, EN_TOP = 104, BAR_H = 158;
const GOLD = '#FFD400', PALE = '#ffe6a3', CREAM = '#fff7e2';
const GHOST = 'rgba(255,247,226,.2)';              // a unit that is not sung yet: the line can be read ahead

const latin = (t) => [...t].some((c) => c.charCodeAt(0) < 128);
let ctx = null;
/** Width of a string as the browser draws it. The fonts are installed on the machine, so they are there when a frame is drawn. */
function width(text, font) {
  if (!ctx) ctx = document.createElement('canvas').getContext('2d');
  ctx.font = font;
  return ctx.measureText(text).width;
}

const layouts = new Map();
/** Where everything of one line sits: the units left to right, and how much the whole bar has to shrink to fit. */
function layout(line) {
  if (layouts.has(line)) return layouts.get(line);
  const chars = [];
  let x = 0;
  line.units.forEach((ch, i) => {
    const big = line.key.includes(i), size = SIZE * (big ? BIG : 1), word = latin(ch);
    const w = word ? width(ch, `900 ${size}px ${FONT}`) + 6 : size + TRACK;
    if (i) x += line.phrase[i] === line.phrase[i - 1] ? (word || latin(line.units[i - 1]) ? WORD : TRACK) : SPACE;
    chars.push({ch, big, word, x0: x, x1: x + w - (word ? 0 : TRACK), phrase: line.phrase[i]});
    x += w;
  });
  const zhW = x;
  const en = line.en;
  const enW = en.reduce((s, t) => s + width(t, `700 ${EN}px ${FONT_EN}`) + [...t].length * 1.5, 0) + (en.length - 1) * SPACE;
  const w = Math.max(zhW, enW) + 2 * PAD;
  const L = {chars, en, zhW, enW, w, fit: Math.min(1, MAX_W / w), zhLeft: PAD + (Math.max(zhW, enW) - zhW) / 2,
             enLeft: PAD + (Math.max(zhW, enW) - enW) / 2};
  layouts.set(line, L);
  return L;
}

function Line({line, f}) {
  const b = beatAt(f), L = layout(line), beats = line.beats;
  const enter = pop(f, beats[0], {damping: 13, stiffness: 190});
  const leave = prog(f, line.out, line.out + 0.12);                    // a line is gone in four frames: the next one comes on the next beat
  const pulse = Math.max(0, Math.cos(b * Math.PI * 2)) * 0.012;       // the bar breathes once a beat, widest on the beat
  let head = -1;                                                        // the unit being sung
  beats.forEach((k, i) => { if (b >= k) head = i; });
  const x0 = L.chars[0].x0, xEnd = L.chars[L.chars.length - 1].x1;
  const headX = head < 0 ? x0 : head === beats.length - 1 ? xEnd
    : lerp(L.chars[head].x0, L.chars[head + 1].x0, prog(f, beats[head], beats[head + 1]));   // the underline runs on to the next unit
  const place = (c) => ({position: 'absolute', left: L.zhLeft + c.x0, top: 11, width: c.x1 - c.x0 + (c.word ? 0 : TRACK), textAlign: 'center',
                         fontFamily: FONT, fontWeight: 900, fontSize: SIZE * (c.big ? BIG : 1), lineHeight: `${ROW}px`});
  return (
    <div style={{position: 'absolute', left: W / 2, top: H - BOTTOM, transformOrigin: '50% 100%',
                 transform: `translate(-50%, -100%) translateY(${(1 - enter) * 60 - leave * 70}px) scale(${L.fit * (0.84 + 0.16 * enter) * (1 + pulse) * (1 - 0.06 * leave)})`,
                 opacity: clamp(enter * 2) * (1 - leave)}}>
      <div style={{position: 'relative', width: L.w, height: BAR_H, borderRadius: 32, ...glassDark,
                   border: '2px solid rgba(255,232,171,.55)', boxShadow: '0 14px 34px rgba(8,10,20,.5), inset 0 1px 1px rgba(255,255,255,.28)'}}>
        {head >= 0 ? <div style={{position: 'absolute', left: L.zhLeft + x0 - 4, top: 12 + ROW - 8, height: 8, borderRadius: 4, background: GOLD,
                                  width: Math.max(0, headX - x0 + 8), boxShadow: `0 0 16px ${GOLD}99`}} /> : null}
        {L.chars.map((c, i) => {
          const k = beats[i];
          if (f < frameAt(k) || !c.big) return null;
          return <div key={`h${i}`} style={{position: 'absolute', left: L.zhLeft + c.x0 - 8, top: 12 + ROW - 30, height: 34, borderRadius: 10,
                                           background: 'rgba(255,212,0,.26)', width: (c.x1 - c.x0 + 16) * easeOut(prog(f, k, k + 0.25))}} />;
        })}
        {L.chars.map((c, i) => {
          const k = beats[i];
          if (f < frameAt(k)) return <div key={i} style={{...place(c), color: GHOST}}>{c.ch}</div>;
          const p = pop(f, k, {damping: 11, stiffness: 260}), bump = decay(f, k, k + 0.5);
          const live = i === head && (i === beats.length - 1 || b < beats[i + 1]);
          return (
            <div key={i} style={{...place(c), color: live ? GOLD : c.big ? PALE : CREAM, textShadow: '0 4px 12px rgba(0,0,0,.55)',
                                 transformOrigin: '50% 80%',
                                 transform: `translateY(${(1 - p) * 36}px) rotate(${(1 - p) * (rnd(i + beats[0]) > 0.5 ? 14 : -14)}deg) scale(${(0.3 + 0.7 * p) * (1 + 0.24 * bump)})`,
                                 opacity: clamp(p * 3)}}>{c.ch}</div>
          );
        })}
        <div style={{position: 'absolute', left: L.enLeft, top: EN_TOP, whiteSpace: 'nowrap', fontFamily: FONT_EN, fontWeight: 700, fontSize: EN,
                     letterSpacing: 1.5, lineHeight: '38px'}}>
          {L.en.map((t, pi) => {
            const i = L.chars.findIndex((c) => c.phrase === pi), k = beats[i];
            const hot = L.chars.some((c, j) => c.phrase === pi && line.key.includes(j));
            if (f < frameAt(k)) return <span key={pi} style={{display: 'inline-block', marginRight: SPACE, color: GHOST}}>{t}</span>;
            const q = pop(f, k, {damping: 14, stiffness: 190});
            return <span key={pi} style={{display: 'inline-block', marginRight: SPACE, color: hot ? PALE : 'rgba(255,247,226,.92)',
                                          opacity: clamp(q * 2), transform: `translateY(${(1 - q) * 18}px)`}}>{t}</span>;
          })}
        </div>
      </div>
      {Object.entries(line.emoji || {}).map(([idx, glyph]) => {
        const i = Number(idx), k = beats[i], c = L.chars[i];
        if (f < frameAt(k)) return null;
        const e = pop(f, k, {damping: 9, stiffness: 240}), life = prog(f, k, k + 2.2);
        return (
          <div key={`e${i}`} style={{position: 'absolute', left: L.zhLeft + (c.x0 + c.x1) / 2 + (c.word ? 0 : TRACK / 2), top: -22 - 74 * life,
                                     fontSize: 82, lineHeight: 1, fontFamily: EMOJI_FONT, filter: 'drop-shadow(0 6px 6px rgba(0,0,0,.45))',
                                     transformOrigin: '50% 100%',
                                     transform: `translate(-50%, -100%) scale(${(0.2 + 0.8 * e) * (1 - 0.25 * life)}) rotate(${(1 - e) * -30}deg)`,
                                     opacity: clamp(e * 2) * (1 - life * life)}}>{glyph}</div>
        );
      })}
    </div>
  );
}

export function Lyrics() {
  const f = useCurrentFrame(), b = beatAt(f);
  const lines = TL.lyrics || [];
  const endcard = TL.events.find((e) => e.kind === 'endcard');
  // the caption leaves with the comments while the end card comes in: the end card is read, not watched
  const fade = endcard ? 1 - prog(f, frameAt(endcard.beat), frameAt(endcard.beat + 1)) : 1;
  if (!lines.length) return null;
  return (
    <AbsoluteFill style={{opacity: fade, pointerEvents: 'none'}}>
      {lines.filter((l) => b >= l.beats[0] && b < l.out + 0.3).map((l) => <Line key={l.beats[0]} line={l} f={f} />)}
    </AbsoluteFill>
  );
}
