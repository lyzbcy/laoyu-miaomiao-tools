import React from 'react';
import {useCurrentFrame} from 'remotion';
import {TL, FONT, beatAt} from './lib';

const bands = [
  {id: 'gold', y: 116, height: 55, size: 31, weight: 800, speed: 24, gap: 32,
   text: TL.channel, ink: '#503314', stops: ['#ffedaf', '#ffdb76', '#f4c451']},
  {id: 'cream', y: 178, height: 41, size: 23, weight: 700, speed: 63, gap: 36,
   text: TL.promo, ink: '#69461c',
   stops: ['#fff5d4', '#ffe9ad', '#f3d594']},
];
const periods = new Map();
function period(band) {
  if (!periods.has(band.id)) {
    const ctx = document.createElement('canvas').getContext('2d');
    ctx.font = `${band.weight} ${band.size}px ${FONT}`;
    periods.set(band.id, ctx.measureText(band.text).width + band.gap);
  }
  return periods.get(band.id);
}

function Ribbon({band, frame}) {
  const w = period(band), h = band.height;
  const x = 8 - (frame / 60 * band.speed) % w;
  const sweep = (beatAt(frame) % 8) / 1.2;
  return <g transform={`translate(0 ${band.y}) rotate(-32)`}>
    <defs>
      <linearGradient id={band.id} x1="0%" y1="0%" x2="0%" y2="100%">
        {band.stops.map((color, i) => <stop key={color} offset={i / 2} stopColor={color} />)}
      </linearGradient>
      <linearGradient id={band.id + "-glint"}><stop stopColor="white" stopOpacity="0"/><stop offset=".5" stopColor="white" stopOpacity=".21"/><stop offset="1" stopColor="white" stopOpacity="0"/></linearGradient>
    </defs>
    <rect x="-100" y={-h/2} width="720" height={h} fill={`url(#${band.id})`} />
    <path d={`M-100 ${-h/2+2}h720`} stroke="#fff9d8" strokeOpacity=".76" strokeWidth="1.5"/>
    {Array.from({length: Math.ceil(580/w)+3}, (_, i) => {
      const left = x+(i-1)*w;
      return <g key={i} fill={band.ink}>
        <text x={left} y="1" dominantBaseline="central" fontFamily={FONT} fontWeight={band.weight} fontSize={band.size}>{band.text}</text>
        <path d={`M${left+w-band.gap/2} -4 l4 4 -4 4 -4 -4z`} opacity=".65"/>
      </g>;
    })}
    {sweep<1 && <rect x={-170+670*sweep} y={-h/2} width="100" height={h} fill={`url(#${band.id}-glint)`}/>}
  </g>;
}

export function CornerWrap() {
  const frame=useCurrentFrame();
  return <svg width="390" height="214" viewBox="0 0 390 214" style={{position:'absolute',left:0,top:0,overflow:'hidden',pointerEvents:'none'}}>
    {bands.map(band => <Ribbon key={band.id} band={band} frame={frame} />)}
  </svg>;
}
