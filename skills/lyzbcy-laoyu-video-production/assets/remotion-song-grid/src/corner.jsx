import React from 'react';
import {useCurrentFrame} from 'remotion';
import {TL, FONT} from './lib';

// The invitation comes from the timeline (consts.py PROMO, with the editor's name filled in), word for word.
const promo = TL.promo;
// Width of a line of text at `size`: full-width glyphs take one em, Latin and digits a bit more than half.
const textWidth = (text, size) => size * Array.from(text).reduce((w, ch) => w + (ch.charCodeAt(0) > 0x2e80 ? 1.02 : 0.58), 0) + size * 1.2;
const channel = [{text: TL.channel, width: textWidth(TL.channel, 24) + 20}];
const lines = [{text: promo, width: textWidth(promo, 19)}];

function Band({baseline, height, items, size, speed, phase, material}) {
  const f = useCurrentFrame();
  const period = items.reduce((sum, item) => sum + item.width, 0);
  const offset = phase - ((f / 60) * speed) % period;
  return (
    <g transform={`translate(0 ${baseline}) rotate(-30)`}>
      <rect x="-90" y={-height / 2} width="620" height={height} fill={`url(#${material})`} stroke="#111" strokeWidth="3.4"/>
      <path d={`M-90 ${-height / 2 + 3} h620`} stroke="#fff4be" opacity=".9" strokeWidth="1.5"/>
      <path d={`M-90 ${height / 2 - 3} h620`} stroke="#9b6c32" opacity=".75" strokeWidth="1"/>
      {[-1, 0, 1, 2, 3, 4].map((n) => {
        let start = offset + n * period;
        return items.map(({text, width}) => {
          const x = start;
          start += width;
          return (
            <g key={n + text.length} transform={`translate(${x} 0)`}>
              <path d="M3 0l4 -4 4 4 -4 4z" fill="#111"/>
              <text x="22" y="1" dominantBaseline="central" fontFamily={FONT} fontSize={size} fontWeight="800"
                    fill="#111" textLength={width - 35} lengthAdjust="spacingAndGlyphs">{text}</text>
            </g>
          );
        });
      })}
    </g>
  );
}

// Two slanted yellow straps with a black outline cross the top-left corner, like the corner of a wrapped gift:
// the channel name on the wide one, the invitation on the narrow one, both scrolling for the whole film.
export function CornerWrap() {
  return (
    <svg width="380" height="216" viewBox="0 0 380 216" style={{position: 'absolute', left: 0, top: 0, overflow: 'hidden', pointerEvents: 'none'}}>
      <defs>
        <linearGradient id="satin" x1="0" y1="0" x2="0" y2="1" gradientUnits="objectBoundingBox">
          <stop stopColor="#edb846"/><stop offset=".37" stopColor="#ffe593"/><stop offset=".68" stopColor="#f9d466"/><stop offset="1" stopColor="#daa23c"/>
        </linearGradient>
        <linearGradient id="champagne" x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#f2c761"/><stop offset=".54" stopColor="#ffe7a1"/><stop offset="1" stopColor="#dcb35e"/>
        </linearGradient>
      </defs>
      <Band baseline={135} height={36} items={channel} size={24} speed={40} phase={14} material="satin"/>
      <Band baseline={181} height={29} items={lines} size={19} speed={62} phase={-8} material="champagne"/>
    </svg>
  );
}
