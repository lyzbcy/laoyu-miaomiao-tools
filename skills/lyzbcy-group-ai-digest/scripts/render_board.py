#!/usr/bin/env python3
"""Local two-section group digest. Renders a preview, not a publishing workflow."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import math
import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from render_radial import (
    AUDIENCES, field, local_profile, model_caption, private_secret, public_source,
    read_plain, timestamp, validated,
)

W, H = 1600, 1940
PAPER="#FFF9EE"
INK="#252F32"
MUTED="#505752"
LINE="#D7C7AE"
COLORS=("#A74431","#236C60","#40568F")
SLOTS=("opc","creator","enthusiast")


def pointer(value):
    value=field(value,460,"rank snapshot evidence")
    if re.fullmatch(r"sha256:[0-9a-f]{64}",value):
        return value
    return public_source(value)


def joined(raw,now,receipt=None,key=None):
    brief=validated(raw,now,receipt,key)
    stamp=timestamp(brief["as_of"])
    boards=raw["board_snapshots"]
    if not isinstance(boards,list) or len(boards)>2:
        raise ValueError("use at most two platform sections per image")
    inputs=raw["map_topics"]
    if not isinstance(inputs,list) or not 1<=len(inputs)<=3:
        raise ValueError("use one to three mapped topics")
    selected={}
    for v in inputs:
        i=v["news_index"]
        if type(i)!=int or not 1<=i<=len(brief["items"]) or i in selected:
            raise ValueError("map topic must point to a unique verified story")
        detail=brief["items"][i-1]
        leaves=v["audience_keywords"]
        if not isinstance(leaves,dict) or set(leaves)!=set(SLOTS):
            raise ValueError("include one short keyword for each audience")
        words={}
        for slot in SLOTS:
            claim=detail["impacts"][slot]["kind"]
            word=field(leaves[slot],6,"audience keyword")
            if ((claim=="none" and word!="暂无") or (claim=="unknown" and word!="待证")):
                raise ValueError("uncertain/no impact cannot become actionable artwork")
            words[slot]=word
        selected[i]={"index":i,"topic":field(v["topic"],9,"map topic"),"leaves":words}
    snapshots=[]; ids=set(); memberships=set()
    for b in boards:
        platform=field(b["platform"],12,"ranking platform")
        title=field(b["board"],14,"ranking name")
        ident=(platform,title)
        if ident in ids: raise ValueError("duplicate board slice")
        ids.add(ident)
        t=timestamp(b["observed_at"])
        if not timedelta(0)<=stamp-t<timedelta(hours=24):
            raise ValueError("ranking evidence is stale or future")
        evidence=pointer(b["evidence_ref"])
        values=b["ranked"]
        if not isinstance(values,list) or not 1<=len(values)<=4:
            raise ValueError("keep one to four measured ranks per platform")
        entries=[]; ranks=set()
        for e in values:
            rank=e["rank"]
            if type(rank)!=int or not 1<=rank<=200 or rank in ranks:
                raise ValueError("original ranks must be integer and unique within a platform")
            ranks.add(rank)
            story=field(e["title"],29,"ranked title")
            idx=e.get("news_index")
            if idx is not None:
                if type(idx)!=int or idx not in selected:
                    raise ValueError("board pointer must match visible map topic")
                entry=brief["items"][idx-1]["discovery"]
                if (entry["method"]!="榜单" or entry["platform"]!=platform or entry["board"]!=title
                        or entry["rank"]!=rank or timestamp(entry["observed_at"])!=t
                        or pointer(entry.get("evidence_ref"))!=evidence):
                    raise ValueError("ranked story and original snapshot do not match")
                if idx in memberships: raise ValueError("ambiguous rank pointer")
                memberships.add(idx)
            entries.append({"rank":rank,"title":story,"news_index":idx})
        snapshots.append({"platform":platform,"board":title,"observed_at":t.astimezone(stamp.tzinfo).isoformat(),
                          "evidence_ref":evidence,"entries":sorted(entries,key=lambda v:v["rank"])})
    if any(brief["items"][i-1]["discovery"]["method"]=="榜单" and i not in memberships for i in selected):
        raise ValueError("missing platform board for a visibly ranked news item")
    return {**brief,"boards":snapshots,"map_topics":list(selected.values())}


def curve(points, sample=36):
    a,b,c,d=points
    xy=[]
    for i in range(sample+1):
        t=i/sample; u=1-t
        xy.append(tuple(u**3*a[k]+3*u*u*t*b[k]+3*u*t*t*c[k]+t**3*d[k] for k in (0,1)))
    return xy


def organic(draw,xy,start,end,color):
    # Fill a continuous tapered ribbon; no repeated straight connectors.
    n=len(xy); a=[]; b=[]
    for i,(x,y) in enumerate(xy):
        vx,vy=(xy[min(n-1,i+1)][j]-xy[max(0,i-1)][j] for j in (0,1))
        norm=max(math.hypot(vx,vy),1); r=(start+(end-start)*i/(n-1))*0.5
        ux,uy=-vy*r/norm,vx*r/norm
        a.append((x+ux,y+uy));b.append((x-ux,y-uy))
    draw.polygon(a+b[::-1],fill=color)
    x,y=xy[-1];r=end/2
    draw.ellipse((x-r,y-r,x+r,y+r),fill=color)


def write_fit(draw, text, point, font, fill, width, anchor="lt"):
    if draw.textlength(text,font=font)>width:
        raise ValueError("image text cannot fit; edit word length instead of clipping")
    draw.text(point,text,font=font,fill=fill,anchor=anchor)


def badge(d,which,x,y,fill):
    """Square briefcase, play triangle, and star; shape is never color-only."""
    if which=="opc":
        d.rounded_rectangle((x-15,y-11,x+15,y+12),radius=4,outline=fill,width=3)
        d.arc((x-6,y-18,x+6,y-6),180,360,fill=fill,width=3)
        d.line((x-12,y-1,x+12,y-1),fill=fill,width=2)
    elif which=="creator":
        d.rounded_rectangle((x-16,y-12,x+16,y+12),radius=5,outline=fill,width=3)
        d.polygon([(x-5,y-7),(x+7,y),(x-5,y+7)],fill=fill)
    else:
        ps=[]
        for k in range(10):
            rad=14 if k%2==0 else 7;theta=k*math.pi/5-math.pi/2
            ps.append((x+rad*math.cos(theta),y+rad*math.sin(theta)))
        d.polygon(ps,fill=fill)


def center(im,d,x,y,sticker):
    # Original local compass-lamp illustration. It has no rendered team name or watermark.
    d.ellipse((x-118,y-115,x+118,y+115),fill="#FFF2CD")
    d.arc((x-139,y-88,x+139,y+83),210,505,fill="#AA6846",width=6)
    if sticker is not None:
        p=sticker.copy();p.thumbnail((186,180),Image.Resampling.LANCZOS)
        im.alpha_composite(p,(x-p.width//2,y-p.height//2))
        return
    d.ellipse((x-65,y-82,x+65,y+47),fill="#F3C260",outline=INK,width=6)
    d.arc((x-45,y-64,x+44,y+21),198,276,fill="#FFF8DA",width=9)
    d.rounded_rectangle((x-32,y+33,x+32,y+72),radius=12,fill="#CF8452",outline=INK,width=6)
    d.line((x-16,y+46,x+16,y+46),fill="#FFF1CE",width=4)
    d.line((x-15,y-9,x+16,y+5,x+43,y-24),fill="#704E3A",width=6,joint="curve")
    for xx,yy in ((x+102,y-69),(x-103,y+55)):
        d.line((xx-12,yy,xx+12,yy),fill="#AA6846",width=5)
        d.line((xx,yy-12,xx,yy+12),fill="#AA6846",width=5)


def draw_report(brief,fontpath,profile):
    im=Image.new("RGBA",(W,H),PAPER); d=ImageDraw.Draw(im)
    fonts={sz:ImageFont.truetype(str(fontpath),sz) for sz in (27,28,31,33,35,37,40,44,49,54,78)}
    d.rounded_rectangle((60,260,1540,686),radius=24,fill="#F8F0E0",outline=LINE,width=2)
    d.line((800,310,800,659),fill=LINE,width=2)
    mark=profile.get("watermark")
    if mark:
        tile=Image.new("RGBA",(450,116))
        ImageDraw.Draw(tile).text((25,31),mark,font=fonts[31],fill=(68,49,31,24))
        tile=tile.rotate(24,resample=Image.Resampling.BICUBIC,expand=True)
        for y in range(-110,H,290):
            for x in range(-100,W,430): im.alpha_composite(tile,(x+(80 if (y+110)%580 else 0),y))
    d=ImageDraw.Draw(im)
    d.text((60,47),"AI 看点",font=fonts[78],fill=INK,anchor="lt")
    d.text((65,142),f"{brief['date']}  /  看原榜，再看影响",font=fonts[37],fill=MUTED,anchor="lt")
    mode=brief["kind"]
    if mode=="fixture":
        d.rounded_rectangle((1084,61,1540,137),radius=18,fill="#F9E7BA")
        d.text((1312,98),"合成样例 · 不可发布",font=fonts[37],fill="#683E1F",anchor="mm")
    d.text((63,207),"01   平台榜单记录",font=fonts[44],fill=INK,anchor="lt")
    d.text((1538,215),"每个平台独立，不作总排名",font=fonts[31],fill=MUTED,anchor="rt")
    if not brief["boards"]:
        d.text((800,458),"本期暂无可核实的公开榜单",font=fonts[40],fill=MUTED,anchor="mm")
    for b,board in enumerate(brief["boards"]):
        x=89+b*744; col=COLORS[b]
        write_fit(d,board["platform"]+" · "+board["board"],(x,292),fonts[40],col,650)
        moment=timestamp(board["observed_at"]).strftime("%m-%d %H:%M")
        clock_label="北京时间" if timestamp(board["observed_at"]).utcoffset()==timedelta(hours=8) else "当地时间"
        write_fit(d,moment+" "+clock_label+"  /  原位次",(x,353),fonts[33],MUTED,626)
        for j,e in enumerate(board["entries"]):
            y=408+j*61
            d.line((x,y+52,x+657,y+52),fill=LINE,width=1)
            d.text((x,y),"#"+str(e["rank"]),font=fonts[40],fill=col,anchor="lt")
            write_fit(d,e["title"],(x+118,y+3),fonts[33],INK,445)
            if e["news_index"] is not None:
                d.text((x+650,y+5),"图"+str(e["news_index"]),font=fonts[31],fill=col,anchor="rt")
    d.text((62,729),"02   一图读懂影响",font=fonts[49],fill=INK,anchor="lt")
    d.text((1538,745),"每条事实和出处见随图源单",font=fonts[31],fill=MUTED,anchor="rt")
    origin=(800,1270)
    config=[
       {"root":((700,1250),(569,1240),(527,1110),(371,1123)), "topic":(420,1184,"mm"),
        "leaves":[(((371,1123),(292,1107),(256,935),(106,942)),(106,912)),
                  (((371,1123),(289,1124),(227,1045),(106,1050)),(106,1020)),
                  (((371,1123),(266,1135),(226,1166),(106,1172)),(106,1142))]},
       {"root":((899,1250),(1031,1240),(1073,1110),(1229,1123)), "topic":(1180,1184,"mm"),
        "leaves":[(((1229,1123),(1308,1107),(1344,935),(1494,942)),(1365,912)),
                  (((1229,1123),(1311,1124),(1373,1045),(1494,1050)),(1365,1020)),
                  (((1229,1123),(1334,1135),(1374,1166),(1494,1172)),(1365,1142))]},
       {"root":((796,1370),(774,1450),(831,1485),(802,1563)), "topic":(800,1508,"mm"),
        "leaves":[(((802,1563),(661,1527),(547,1660),(303,1652)),(320,1622)),
                  (((802,1563),(785,1638),(811,1657),(800,1734)),(750,1684)),
                  (((802,1563),(942,1517),(1069,1659),(1313,1652)),(1180,1622))]}
     ]
    for j,v in enumerate(brief["map_topics"]):
        col=COLORS[j]; loc=config[j]
        organic(d,curve(loc["root"]),42,16,col)
        for leaf,_ in loc["leaves"]:organic(d,curve(leaf),9,4,col)
        x,y,a=loc["topic"]
        text="图"+str(v["index"])+" "+v["topic"]
        # Negative space under left/right roots or centered on lower stem.
        bb=d.textbbox((x,y),text,font=fonts[44],anchor=a)
        d.rounded_rectangle((bb[0]-9,bb[1]-7,bb[2]+9,bb[3]+7),radius=8,fill=PAPER)
        write_fit(d,text,(x,y),fonts[44],col,500,anchor=a)
        origin_label=brief["items"][v["index"]-1]["discovery"]["method"]
        if origin_label!="榜单":
            stamp_label="非榜单 · "+origin_label
            by=y+50
            if j==2: x+=190
            bb=d.textbbox((x,by),stamp_label,font=fonts[28],anchor="mm")
            d.rounded_rectangle((bb[0]-5,bb[1]-4,bb[2]+5,bb[3]+4),radius=6,fill=PAPER)
            d.text((x,by),stamp_label,font=fonts[28],fill=MUTED,anchor="mm")
        for k,((_,xy),slot) in enumerate(zip(loc["leaves"],SLOTS)):
            x,y=xy
            y-=18
            word=v["leaves"][slot]
            if j==1 or (j==2 and k==1):
                right=x+126 if j==1 else 776
                sw=d.textlength(word,font=fonts[40])
                d.text((right,y),word,font=fonts[40],fill=col,anchor="rt")
                badge(d,slot,right-sw-23,y+15,col)
            else:
                d.text((x+37,y),word,font=fonts[40],fill=col,anchor="lt")
                badge(d,slot,x+10,y+15,col)
    center(im,d,*origin,profile.get("sticker"))
    legends=("单人公司 OPC","AI 短视频博主","AI 爱好者")
    d.line((60,1770,1540,1770),fill=LINE,width=2)
    for j,(slot,l) in enumerate(zip(SLOTS,legends)):
        x=112+j*500;badge(d,slot,x,1813,INK)
        d.text((x+27,1798),l,font=fonts[35],fill=INK,anchor="lt")
    write_fit(d,model_caption(brief),(63,1862),fonts[28],MUTED,1086)
    d.text((1540,1860),"AI 结论注意甄别",font=fonts[35],fill=INK,anchor="rt")
    buf=io.BytesIO(); im.convert("RGB").save(buf,format="PNG",optimize=True)
    return buf.getvalue()


def create(raw,font,visual,out,now,receipt=None,key=None,stage_preview=False):
    brief=joined(raw,now,receipt,key)
    if stage_preview and brief["kind"]!="live":
        raise ValueError("synthetic and design previews must remain in the QA folder")
    png=draw_report(brief,font,visual)
    out.mkdir(mode=0o700,exist_ok=False)
    m={**brief,"renderer":"local-pillow-two-section","preview_only":True,
       "image_sha256":hashlib.sha256(png).hexdigest(),
       "output_kind":"OFFLINE_FIXTURE" if brief["kind"]=="fixture" else "LIVE_PREVIEW_NOT_SENT"}
    for path,data in (("digest.png",png),("sources.json",json.dumps(m,ensure_ascii=False,indent=2).encode("utf-8")+b"\n")):
        with (out/path).open("xb") as st:st.write(data)
    if stage_preview:
        # Unix-only, no posting role; signed preview is always non-queueable.
        from retain_images import publish_finalized
        name="ai-digest-"+brief["date"].replace("-","")+"-preview.png"
        sha=publish_finalized(out/"digest.png",name)
        if sha!=m["image_sha256"]:
            raise ValueError("staged preview content changed")
    return m


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path,required=True);p.add_argument("--font",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--visual-profile",type=Path)
    p.add_argument("--research-receipt",type=Path);p.add_argument("--research-auth-key",type=Path)
    p.add_argument("--stage-preview",action="store_true",help="register an actual signed, non-queueable image in the private 72h outbox")
    a=p.parse_args()
    try:
        os.umask(0o077)
        raw=json.loads(read_plain(a.report))
        receipt=json.loads(read_plain(a.research_receipt)) if a.research_receipt else None
        key=private_secret(a.research_auth_key) if a.research_auth_key else None
        create(raw,a.font,local_profile(a.visual_profile),a.out,datetime.now(timezone.utc),receipt,key,a.stage_preview)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        p.exit(2,f"Preview refused ({type(exc).__name__}). Check ranks, source receipts, keywords and font.\n")
    print("Digest PNG and source list created; no network or delivery actions.")


if __name__=="__main__":
    main()
