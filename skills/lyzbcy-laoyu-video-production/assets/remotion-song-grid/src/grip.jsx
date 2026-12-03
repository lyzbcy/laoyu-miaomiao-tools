import React from 'react';
import {AbsoluteFill, Img, OffthreadVideo, staticFile, useCurrentFrame, useVideoConfig, spring, interpolate, Easing} from 'remotion';
import {FONT} from './lib';
const font={zh:FONT,en:'Arial,sans-serif'};

const ivory='#fff9ea', gold='#ffdf8a';
const clamp={extrapolateLeft:'clamp',extrapolateRight:'clamp'};
const smooth=(f,a,b)=>interpolate(f,[a,b],[0,1],{...clamp,easing:Easing.inOut(Easing.cubic)});
const direction=i=>i%2===0?-1:1;
const pulse=age=>age>=0?Math.exp(-age/8):0;
const glass={background:'linear-gradient(130deg,rgba(28,23,25,.92),rgba(43,35,33,.84))',border:'2px solid #fff1ca82',boxShadow:'0 12px 28px #1c151442',borderRadius:23,color:ivory};
const small={fontSize:18,fontFamily:font.en,fontWeight:650,letterSpacing:1.4};

// Thumb pivots at the thenar eminence. The palm stays anchored off the lower right edge.
const thumb='M-39 37 C-52 5 -62 -25 -76 -60 L-115 -143 C-125 -165 -121 -182 -108 -190 C-94 -199 -78 -193 -69 -177 L-16 -97 Q-2 -74 20 -59 Q54 -34 63 4 L69 45Z';
const nail='M-108 -170 Q-105 -185 -95 -183 Q-88 -181 -82 -169 L-70 -148 Q-77 -135 -90 -140Z';
const pivot=[1807,1004];
const fingertip=angle=>{
  const a=angle*Math.PI/180;
  return [pivot[0]-103*Math.cos(a)+191*Math.sin(a),pivot[1]-103*Math.sin(a)-191*Math.cos(a)];
};

function guidePose(frame,beats){
  const index=beats.findLastIndex(b=>frame>=b-10);
  if(index<0)return {angle:0,index,accent:0};
  const u=smooth(frame,beats[index]-10,beats[index]+2);
  const from=index===0?0:direction(index-1)*26;
  return {angle:from+(direction(index)*26-from)*u,index,accent:pulse(frame-beats[index])};
}

// Both the hand and the footage consume this impact curve. At double time a
// practice-style early preview would point the other way before the image lands.
function impactPose(frame,cue,fps){
  const index=cue.hits.findLastIndex(beat=>frame>=beat);
  const age=index<0?0:frame-cue.hits[index];
  const follow=spring({frame:age,fps,config:{mass:.48,stiffness:325,damping:16}});
  return {index,age,follow};
}

export const GripGuide=({cue})=>{
  const frame=useCurrentFrame();
  const {fps}=useVideoConfig();
  if(frame<cue.start||frame>=cue.end)return null;
  const official=frame>=cue.hits[0];
  const beats=official?cue.hits:cue.practice;
  const impact=impactPose(frame,cue,fps);
  const dirAtHit=direction(Math.max(0,impact.index));
  const pose=official
    ? {index:impact.index,angle:dirAtHit*26*(2*impact.follow-1),accent:pulse(impact.age)}
    : guidePose(frame,beats);
  const ready=frame>=cue.ready&&!official;
  const setup=frame<cue.practice[0]-10;
  const angle=pose.angle;
  const [x,y]=fingertip(angle);
  const dir=pose.index<0?-1:direction(pose.index);
  const fade=1-smooth(frame,cue.release,cue.end);
  const label=setup?'横握手机，右拇指贴合轮廓':ready?'准备，下一拍推！':official?(pose.index===0?'开推！向左':'向'+(dir<0?'左':'右')+'推！'):'跟着轮廓练四拍';
  const sub=setup?'Hold sideways · match the outline':ready?'Ready · push on the beat':official?(dir<0?'PUSH LEFT':'PUSH RIGHT'):'Practice · sway left and right';
  return <AbsoluteFill style={{pointerEvents:'none',opacity:fade,fontFamily:font.zh,overflow:'hidden'}}>
    <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{position:'absolute',filter:'drop-shadow(0 3px 4px #16100da6)'}}>
      <path d="M1766 1050Q1764 1006 1760 975Q1755 937 1788 937Q1822 928 1848 897Q1876 862 1925 843L1960 1110Z" fill="#392f2b80" stroke={ivory} strokeWidth="5"/>
      <path d="M1862 962Q1883 934 1923 920M1881 987q16 -16 45 -23" stroke={ivory} opacity=".65" strokeWidth="3" fill="none"/>
      {[-26,26].map(a=><path key={a} d={thumb} transform={'translate('+pivot.join(' ')+') rotate('+a+')'} stroke={ivory} fill="none" strokeDasharray="9 10" opacity={official?.32:.59} strokeWidth="3"/>)}
      <path d="M1600 865Q1670 754 1808 776m-18 -12l18 12 -19 12M1601 843l-2 22 22 -5" fill="none" stroke={gold} strokeWidth="5" strokeLinecap="round"/>
      <g transform={'translate('+pivot.join(' ')+') rotate('+angle+')'}>
        <path d={thumb} fill="#57483ae6" stroke={ivory} strokeWidth="6" strokeLinejoin="round"/>
        <path d={nail} fill="#e6d4bba6" stroke={ivory} strokeWidth="3"/>
        <path d="M-96 -123q10 4 22 -6m-17 18q10 3 21 -6" stroke={ivory} opacity=".65" strokeWidth="2.5" fill="none"/>
      </g>
      {pose.accent>.08&&<circle cx={x} cy={y} r={17+35*(1-pose.accent)} stroke={gold} strokeWidth={5} opacity={pose.accent} fill="none"/>}
    </svg>
    <div style={{position:'absolute',right:64,top:official?632:608,...glass,padding:'12px 22px',textAlign:'center'}}>
      <b style={{fontSize:official?33:31}}>{label}</b><div style={{...small,color:gold,marginTop:2}}>{sub}</div>
      {!setup&&!ready&&!official&&<div style={{display:'flex',justifyContent:'center',gap:7,marginTop:7}}>{beats.map((b,i)=><i key={b} style={{width:40,height:5,borderRadius:4,background:i<=pose.index?gold:'#ffffff45'}}/>)}</div>}
    </div>
  </AbsoluteFill>;
};

export const PushFootage=({cue,poster,children})=>{
  const f=useCurrentFrame(), {fps}=useVideoConfig();
  const {index,age,follow}=impactPose(f,cue,fps);
  const dir=direction(Math.max(0,index));
  const fast=index>=cue.fastFrom;
  const travel=i=>(i<0?0:direction(i)*(i<cue.fastFrom?241:396));
  const settle=1-smooth(f,cue.release,cue.end);
  const engagement=smooth(f,cue.ready,cue.hits[0]+1)*settle;
  const x=index<0?0:(travel(index-1)+(travel(index)-travel(index-1))*follow)*settle;
  const zoom=fast?smooth(f,cue.hits[cue.fastFrom]-1,cue.hits[cue.fastFrom]+3)*settle:0;
  const width=1920-432*engagement-322*zoom;
  const height=1080-222*engagement-204*zoom;
  const kick=index<0?0:pulse(age-1)*settle;
  const bump=index<0?0:pulse(age-4)*settle;
  const tilt=dir*(kick*4-bump*1.5);
  const border=engagement*6;
  const mediaStyle={width:'100%',height:'100%',objectFit:'cover',display:'block',
    transform:'scale('+(1+.48*zoom+.04*kick)+')',transformOrigin:'50% 34%'};
  return <AbsoluteFill style={{overflow:'hidden',background:'#27201e',perspective:1400}}>
    {engagement>0&&<Img src={staticFile(poster)} style={{width:'100%',height:'100%',objectFit:'cover',filter:'blur(20px) brightness(.44)',transform:'scale(1.10) translateX('+(-x*.042)+'px)'}}/>}
    <div style={{position:'absolute',left:960-width/2,top:540-height/2,width,height,boxSizing:'border-box',overflow:'hidden',
      borderRadius:engagement*30,border:border+'px solid '+gold,boxShadow:engagement>0?'0 24px 65px #110b0b9c':'none',
      transform:'translateX('+x+'px) rotate('+tilt+'deg) skewX('+(-dir*kick*2.7)+'deg) scale('+(1+.025*kick-.035*bump)+','+(1-.02*kick+.03*bump)+')'}}>
      <div style={{position:'absolute',inset:0,...mediaStyle,overflow:'hidden'}}>
        <div style={{position:'absolute',left:'50%',top:'50%',width:1920,height:1080,transform:'translate(-50%,-50%) scale('+Math.max(width/1920,height/1080)+')'}}>{children}</div>
      </div>
    </div>
    {index>=0&&age<18&&<svg width="1920" height="1080" style={{position:'absolute',opacity:(1-age/18)*settle}}>
      <g transform={dir>0?'translate(1920 0) scale(-1 1)':undefined} stroke={ivory} strokeLinecap="round">
        {[0,1,2,3,4,5].map(i=><path key={i} d={'M'+(16+i%3*22)+' '+(334+i*61)+' l'+(100+42*Math.sin(i*4)+age*10)+' '+(i-2.5)*8} strokeWidth={i%2===0?7:3}/>)}
      </g>
    </svg>}
  </AbsoluteFill>;
};
