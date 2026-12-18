#!/usr/bin/env python3
"""Render a source-auditable, local PNG. Never fetches, schedules, or sends."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import io
import json
import math
import os
import re
import sys
import stat
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

AUDIENCES = (("opc", "OPC"), ("creator", "AI短视频博主"), ("enthusiast", "AI爱好者"))
COLORS = ("#096C58", "#204D97", "#8B4D18", "#65479B", "#9F365B", "#2F6174")
ICONS = {"tools", "image", "video", "audio", "model", "business"}
W = 1440
BATCH_SCOPE = {"fixture", "live"}
BANNED = {"unknown", "pending", "待回读", "未知", "ai", "gpt", "none", "助手", "default", "auto"}

def field(value, maximum, label):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= maximum or any(
        unicodedata.category(ch).startswith("C") for ch in value
    ):
        raise ValueError(f"{label}: missing, too long, or contains control characters")
    return value.strip()


def timestamp(value):
    t = datetime.fromisoformat(field(value, 40, "timestamp").replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("timestamp: specify offset")
    return t


def public_source(value):
    u = urlsplit(field(value, 460, "source URL"))
    host = u.hostname or ""
    if (u.scheme != "https" or u.netloc != host or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}", host)
            or host.endswith((".local", ".internal", ".localhost", ".invalid", ".test"))
            or not u.path or u.path == "/" or u.query or u.fragment):
        raise ValueError("source URL must be canonical public HTTPS with an article path")
    return u.geturl()


def read_plain(path, cap=1_000_000):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > cap:
        raise ValueError("expected a regular local file inside the size cap")
    return path.read_bytes()


def local_profile(path):
    if path is None:
        return {}
    p = path.expanduser().absolute()
    if p.is_symlink() or p.resolve().parts != p.parts or any((q / ".git").exists() for q in p.parents):
        raise ValueError("visual profile must reside outside any Git repository or symlink")
    data = json.loads(read_plain(p))
    if not isinstance(data, dict) or set(data) - {"watermark", "sticker"}:
        raise ValueError("visual profile allows only watermark and sticker")
    if "watermark" in data:
        field(data["watermark"], 30, "watermark")
    if "sticker" in data:
        name = field(data["sticker"], 140, "sticker")
        if Path(name).name != name or not name.endswith(".png"):
            raise ValueError("use a PNG filename in the private visual profile directory")
        candidate = p.parent / name
        if Path(__file__).resolve().parents[1] in candidate.resolve().parents:
            raise ValueError("stickers must be private assets outside the Skill")
        with Image.open(io.BytesIO(read_plain(candidate, 2_000_000))) as im:
            if im.format != "PNG" or im.width > 1600 or im.height > 1600:
                raise ValueError("sticker must be PNG within 1600x1600")
            data["sticker"] = im.convert("RGBA")
    return data



def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False).encode("utf-8")


def private_secret(keypath):
    p=keypath.expanduser().absolute()
    if (p.is_symlink() or p.resolve()!=p or any((q/".git").exists() for q in p.parents)
            or stat.S_IMODE(p.stat().st_mode)&0o077 or p.stat().st_uid != os.geteuid()):
        raise ValueError("research verification key must be private and owned by the render user")
    key=read_plain(p,64)
    if len(key)!=32: raise ValueError("expected 32 random key bytes")
    return key


def verify_research_receipt(receipt,key,raw,now):
    if not isinstance(receipt,dict) or not isinstance(key,bytes) or len(key)!=32:
        raise ValueError("independent signed runtime response receipt required for live rendering")
    signed={k:v for k,v in receipt.items() if k!="hmac_sha256"}
    if set(signed)!={"schema","provider","model_id","run_id","completed_at","retrieval","report_sha256"}:
        raise ValueError("invalid research receipt fields")
    exp=hmac.new(key,canonical(signed),hashlib.sha256).hexdigest()
    proof=receipt.get("hmac_sha256")
    if not isinstance(proof,str) or not hmac.compare_digest(exp,proof):
        raise ValueError("invalid research receipt signature")
    if signed["schema"]!=1 or signed["retrieval"]!="public-web":
        raise ValueError("receipt is not from an actual public-web run")
    if any(signed[k]!=raw["research"][k] for k in ("provider","model_id","run_id","completed_at")):
        raise ValueError("receipt runtime metadata conflicts with the batch")
    if signed["report_sha256"]!=hashlib.sha256(canonical(raw)).hexdigest():
        raise ValueError("report differs from the signed research batch")
    completed=timestamp(signed["completed_at"])
    if not timedelta(0)<=now-completed <= timedelta(hours=12):
        raise ValueError("research receipt not fresh")


def batch_header(raw, now, receipt=None, key=None):
    if not isinstance(raw, dict) or raw.get("schema") != 1 or raw.get("kind") not in BATCH_SCOPE:
        raise ValueError("batch schema or kind invalid")
    env = raw["research"]
    run_id = field(env["run_id"], 90, "research run ID")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", run_id):
        raise ValueError("research run ID must be non-identifying")
    model = field(env["model_id"], 72, "research model ID")
    provider = field(env["provider"], 32, "research provider")
    if model.casefold() in BANNED or (raw["kind"] == "live" and (
        "fixture" in model.casefold() or env.get("evidence") != "runtime-response"
    )):
        raise ValueError("actual research response model metadata required")
    as_of = timestamp(raw["as_of"])
    tz = ZoneInfo(field(raw.get("timezone", "Asia/Shanghai"), 48, "timezone"))
    generated = timestamp(env["completed_at"])
    if not as_of - timedelta(hours=24) <= generated <= as_of:
        raise ValueError("research and batch dates disagree")
    if raw["kind"] == "live":
        if as_of.astimezone(tz).date()!=now.astimezone(tz).date() or not timedelta(0)<=now-as_of<=timedelta(hours=12):
            raise ValueError("not a current-day batch in configured timezone")
        verify_research_receipt(receipt,key,raw,now)
    return {"kind":raw["kind"],"as_of":as_of.astimezone(tz).isoformat(),"retrieval_verified":raw["kind"]=="live","date":as_of.astimezone(tz).date().isoformat(),
            "research":{"provider":provider,"model_id":model,"run_id":run_id,"evidence":env.get("evidence","fixture"),
                        "completed_at":generated.isoformat()}}


def validated(raw, now, receipt=None, key=None):
    header = batch_header(raw, now, receipt, key)
    as_of = timestamp(header["as_of"])
    rows = raw["items"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 6:
        raise ValueError("expected 1–6 individually sourced news stories; no content means no PNG")
    urls, titles, result = set(), set(), []
    for row in rows:
        title = field(row["title"], 36, "title")
        icon = row["icon"]
        if icon not in ICONS:
            raise ValueError("unrecognized visual icon")
        fact = field(row["fact"], 50, "fact")
        event = timestamp(row["event_at"])
        if not timedelta(0) <= as_of - event < timedelta(hours=24):
            raise ValueError("event time outside the previous 24 hours")
        src = row["source"]
        primary = public_source(src["url"])
        publisher = field(src["publisher"], 16, "original publisher")
        if src.get("verified") is not True:
            raise ValueError("primary original not confirmed by research")
        if primary in urls or title.casefold() in titles:
            raise ValueError("duplicate title or primary article")
        urls.add(primary); titles.add(title.casefold())
        found = row["discovery"]
        observed = timestamp(found["observed_at"])
        if not timedelta(0) <= as_of - observed < timedelta(hours=24):
            raise ValueError("discovery timestamp invalid")
        method = found["method"]
        if method not in ("榜单", "站内搜索", "官方直查", "编辑精选"):
            raise ValueError("discovery method invalid")
        entry = {"method":method, "platform":field(found["platform"], 24, "discovery platform"),
                 "observed_at":observed.isoformat()}
        if method == "榜单":
            if type(found.get("rank")) != int or not 1 <= found["rank"] <= 200:
                raise ValueError("ranked claims require the actual observed rank")
            entry.update(rank=found["rank"], board=field(found["board"], 35, "board name"))
            ref=found.get("evidence_ref")
            if ref is not None:
                ref=field(ref,460,"ranking evidence reference")
                entry["evidence_ref"]=ref if re.fullmatch(r"sha256:[0-9a-f]{64}",ref) else public_source(ref)
            elif raw["kind"]=="live":
                raise ValueError("live rank requires public URL or retained snapshot hash")
        elif "rank" in found:
            raise ValueError("do not present search/editorial suggestions as a ranking")
        keys = row["keywords"]
        if not isinstance(keys, list) or not 2 <= len(keys) <= 3:
            raise ValueError("each branch requires 2–3 keywords")
        keys = [field(x, 9, "keyword") for x in keys]
        if len({x.casefold() for x in keys}) != len(keys):
            raise ValueError("duplicate keywords")
        impact = row["impacts"]
        if not isinstance(impact, dict) or set(impact) != {key for key, _ in AUDIENCES}:
            raise ValueError("exactly OPC, short-video creator and AI enthusiast impacts required")
        claims = {}
        for key, _ in AUDIENCES:
            v = impact[key]
            kind = v["kind"]
            if kind not in ("inference", "unknown", "none"):
                raise ValueError("impacts are inference, unknown, or none")
            claims[key] = {"kind":kind, "text":field(v["text"], 25, key)}
        result.append({"title":title,"event_at":event.isoformat(),"fact":fact,"keywords":keys,
                       "discovery":entry,"source":{"url":primary,"publisher":publisher},"icon":icon,"impacts":claims})
    return {**header, "items":result}


def wrap(draw, text, font, maxwidth, maxlines):
    lines, current = [], ""
    for char in text:
        if current and draw.textlength(current + char, font=font) > maxwidth:
            # Never leave closing punctuation alone at the start of a Chinese line.
            if char in "，。！？；：、）》】」』〉…％,.!?;:)" and len(current)>1:
                lines.append(current[:-1])
                current = current[-1] + char
            else:
                lines.append(current)
                current = char
        else:
            current += char
    if current:
        lines.append(current)
    if len(lines) > maxlines:
        raise ValueError("copy overflow: shorten the text rather than clipping from the graphic")
    return lines


def lines_at(draw, text, font, x, y, width, count, fill, leading):
    ls = wrap(draw, text, font, width, count)
    for i, line in enumerate(ls):
        draw.text((x, y + i * leading), line, fill=fill, font=font, anchor="lt")
    return len(ls)


def cubic(start, end, side):
    x,y = start; k,l = end
    # Both handles are horizontal: the result leaves and enters the nodes smoothly.
    a,b = x + 96 * side, y
    c,d = k - 52 * side, l
    return [((1-t)**3*x+3*(1-t)**2*t*a+3*(1-t)*t*t*c+t**3*k,
             (1-t)**3*y+3*(1-t)**2*t*b+3*(1-t)*t*t*d+t**3*l)
            for t in (i/48 for i in range(49))]


def glyph(draw, mode, x, y, col):
    if mode == "video":
        draw.rounded_rectangle((x-16,y-11,x+16,y+11),radius=4,outline=col,width=2)
        draw.polygon([(x-4,y-6),(x+7,y),(x-4,y+6)],fill=col)
    elif mode == "image":
        draw.rounded_rectangle((x-15,y-12,x+15,y+12),radius=4,outline=col,width=2)
        draw.ellipse((x+4,y-7,x+9,y-2),fill=col)
        draw.line([(x-12,y+8),(x-4,y),(x+2,y+5),(x+8,y+1),(x+12,y+8)],fill=col,width=2)
    elif mode == "model":
        for a,b in ((-14,0),(13,-9),(13,10)):
            draw.line([(x,y),(x+a,y+b)],fill=col,width=2)
            draw.ellipse((x+a-3,y+b-3,x+a+3,y+b+3),fill=col)
        draw.ellipse((x-4,y-4,x+4,y+4),fill=col)
    elif mode == "audio":
        for off,h in ((-12,4),(-6,8),(0,12),(6,8),(12,4)):
            draw.line([(x+off,y-h),(x+off,y+h)],fill=col,width=3)
    elif mode == "business":
        draw.line([(x-14,y-10),(x-14,y+11),(x+14,y+11)],fill=col,width=2)
        for a,b in ((-10,6),(0,2),(10,-7)):
            draw.line([(x+a,y+b),(x+a,y+9)],fill=col,width=5)
    else:
        draw.ellipse((x-12,y-12,x+12,y+12),outline=col,width=2)
        draw.line([(x-6,y+1),(x-1,y+5),(x+8,y-6)],fill=col,width=2)



def discovery_label(item,i,batch):
    d=item["discovery"]
    observed=timestamp(d["observed_at"]).astimezone(timestamp(batch["as_of"]).tzinfo).strftime("%H:%M")
    who=d["platform"]
    if len(who)>7: who=who[:7]+"…"
    what=("榜单 #"+str(d["rank"])) if d["method"]=="榜单" else d["method"]
    return f"[{i+1}] {who} · {what} · {observed}"


def model_caption(batch):
    if not batch["retrieval_verified"]:
        return "未联网，合成演练"
    return "由 "+batch["research"]["model_id"]+" 从公开网络自动检索与整理"


def render(batch, fontpath, profile):
    hcard, step, top = 456, 486, 252
    rows = math.ceil(len(batch["items"]) / 2)
    H = top + hcard + (rows - 1) * step + 152
    canvas = Image.new("RGBA", (W,H), "#EAF1F8")
    draw = ImageDraw.Draw(canvas)
    fonts = {n: ImageFont.truetype(str(fontpath),n) for n in (22,23,24,26,27,28,31,34,38,51,70)}
    ink, muted = "#14253D", "#4C607B"
    hubx, huby = W//2, top+(hcard+(rows-1)*step)//2
    boxes=[]
    for i,item in enumerate(batch["items"]):
        side = -1 if i%2==0 else 1
        x,y = (40 if side<0 else 842), top+(i//2)*step
        color=COLORS[i]
        box=(x,y,x+558,y+hcard)
        boxes.append(box)
        start = (hubx + 66 * side, huby+((i//2)-(rows-1)/2)*17)
        end=((x+558 if side<0 else x), y+166)
        draw.line(cubic(start,end,side), fill=color, width=8, joint="curve")
        draw.rounded_rectangle(box,radius=26, fill="#FCFDFF",outline="#C5D4E5",width=2)
    draw.ellipse((hubx-91,huby-91,hubx+91,huby+91),fill="#233C61",outline="#A5C2EA",width=5)
    draw.text((20,0),"",font=fonts[22],fill=ink)
    mark=profile.get("watermark")
    if mark:
        tile=Image.new("RGBA",(425,104),(0,0,0,0))
        ImageDraw.Draw(tile).text((22,25),mark,font=fonts[27],fill=(26,60,105,26))
        tile=tile.rotate(24, resample=Image.Resampling.BICUBIC,expand=True)
        for y in range(-140,H,220):
            for x in range(-145,W,350):
                canvas.alpha_composite(tile,(x+(70 if y%440 else 0),y))
    draw=ImageDraw.Draw(canvas)
    draw.text((40,42),"AI 看点",font=fonts[70],fill=ink,anchor="lt")
    draw.text((43,130),batch["date"] + "   /   单条事实 + 三类读者",font=fonts[28],fill=muted,anchor="lt")
    draw.text((43,181),"事实见原文，读者影响为分析。AI 结论注意甄别。",font=fonts[24],fill=muted,anchor="lt")
    if batch["kind"]=="fixture":
        draw.rounded_rectangle((1032,56,1399,123),radius=14,fill="#FFF1C7")
        draw.text((1215,90),"合成样例 · 不可发布",font=fonts[28],fill="#6E460E",anchor="mm")
    if profile.get("sticker") is not None:
        badge=profile["sticker"].copy(); badge.thumbnail((64,64), Image.Resampling.LANCZOS)
        canvas.alpha_composite(badge,(hubx-badge.width//2,huby-61))
    else:
        draw.line([(hubx-21,huby-35),(hubx-3,huby-19),(hubx+22,huby-43)],fill="#B3D7FF",width=7)
    draw.text((hubx,huby+22),"AI",font=fonts[51],fill="white",anchor="mm")
    for i, (item,box) in enumerate(zip(batch["items"],boxes)):
        x,y,_,_=box; col=COLORS[i]
        draw.ellipse((x+19,y+12,x+77,y+70),fill="#E3EDFA")
        glyph(draw,item["icon"],x+48,y+41,col)
        lines_at(draw," / ".join(item["keywords"]),fonts[22],x+92,y+28,423,2,col,24)
        lines_at(draw,item["title"],fonts[38],x+24,y+82,504,2,ink,43)
        lines_at(draw,"事实  "+item["fact"],fonts[24],x+24,y+178,504,2,ink,28)
        draw.line((x+24,y+242,x+530,y+242),fill="#D5E0EF",width=2)
        for j,(key,label) in enumerate(AUDIENCES):
            ly=y+254+58*j
            v=item["impacts"][key]
            tag={"inference":"推断","unknown":"不确定","none":"无直接影响"}[v["kind"]]
            # Labels fixed in the left gutter; text hard-fails rather than spilling over.
            draw.text((x+24,ly),label,font=fonts[22],fill=col,anchor="lt")
            lines_at(draw,tag+"·"+v["text"],fonts[23],x+172,ly,350,2,ink,27)
        draw.text((x+24,y+433),discovery_label(item,i,batch),font=fonts[22],fill=col,anchor="lt")
    fy=H-112
    ysep=fy-16
    draw.line((40,ysep,W-40,ysep),fill="#CBD8E8",width=2)
    lines_at(draw,model_caption(batch),fonts[23],40,fy,1350,1,muted,28)
    draw.text((40,fy+40),"本机排版 · 非模型生图   /   逐条原文、发现路径和时点见来源清单",
              font=fonts[24],fill=muted,anchor="lt")
    b=io.BytesIO()
    canvas.convert("RGB").save(b, format="PNG", optimize=True)
    return b.getvalue()



def render_mobile(batch, fontpath, profile):
    """One-column handoff for 375px-wide chat viewers; one branch per story."""
    width, step, top = 750, 446, 294
    height=top+len(batch["items"])*step+144
    im=Image.new("RGBA",(width,height),"#EAF1F8")
    draw=ImageDraw.Draw(im)
    f={n:ImageFont.truetype(str(fontpath),n) for n in (22,24,25,26,28,32,35,38,47)}
    ink="#14253D"; muted="#435873"; mark=profile.get("watermark")
    for i,item in enumerate(batch["items"]):
        x=48 if i%2==0 else 68; y=top+i*step; col=COLORS[i]
        draw.line(cubic((25,y-33),(x,y+37),1),fill=col,width=7)
        draw.rounded_rectangle((x,y,708,y+421),radius=25,fill="#FCFDFF",outline="#C7D7E8",width=2)
    if mark:
        tile=Image.new("RGBA",(375,90),(0,0,0,0))
        ImageDraw.Draw(tile).text((12,22),mark,font=f[28],fill=(24,54,92,28))
        tile=tile.rotate(25,resample=Image.Resampling.BICUBIC,expand=True)
        for y in range(-90,height,190):
            for x in range(-76,width,270):im.alpha_composite(tile,(x+(64 if y%380 else 0),y))
    draw=ImageDraw.Draw(im)
    draw.rounded_rectangle((45,38,707,250),radius=32,fill="#263E62")
    draw.text((76,65),"AI 看点",font=f[47],fill="white",anchor="lt")
    draw.text((79,129),batch["date"]+"  /  手机阅读版",font=f[28],fill="#C5DDFB",anchor="lt")
    draw.text((79,176),"事实见原文，AI 结论注意甄别",font=f[24],fill="white",anchor="lt")
    if batch["kind"]=="fixture":
        draw.text((79,215),"合成样例 · 不可发布",font=f[25],fill="#FFE1A8",anchor="lt")
    if profile.get("sticker") is not None:
        badge=profile["sticker"].copy();badge.thumbnail((104,104),Image.Resampling.LANCZOS)
        im.alpha_composite(badge,(640-badge.width//2,178-badge.height//2))
    for i,item in enumerate(batch["items"]):
        x=48 if i%2==0 else 68; y=top+i*step; color=COLORS[i]
        l=x+24
        glyph(draw,item["icon"],l+17,y+36,color)
        lines_at(draw," / ".join(item["keywords"]),f[24],l+50,y+24,500,2,color,23)
        lines_at(draw,item["title"],f[35],l,y+67,594,2,ink,41)
        lines_at(draw,"事实  "+item["fact"],f[26],l,y+154,590,2,ink,30)
        draw.line((l,y+218,683,y+218),fill="#D3DEED",width=2)
        for j,(key,label) in enumerate(AUDIENCES):
            t=y+231+j*52
            v=item["impacts"][key]
            tag={"inference":"推断","unknown":"不确定","none":"无直接影响"}[v["kind"]]
            draw.text((l,t),label,font=f[24],fill=color,anchor="lt")
            lines_at(draw,tag+"·"+v["text"],f[24],l+160,t,400,2,ink,25)
        draw.text((l,y+394),discovery_label(item,i,batch),font=f[22],fill=color,anchor="lt")
    oy=height-110
    lines_at(draw,model_caption(batch),f[22],47,oy,646,2,muted,24)
    draw.text((47,oy+56),"本机排版 · 非模型生图  /  逐条出处见清单",
              font=f[24],fill=muted,anchor="lt")
    b=io.BytesIO()
    im.convert("RGB").save(b,format="PNG",optimize=True)
    return b.getvalue()


def create(raw, font, profile, out, now, receipt=None, key=None):
    batch = validated(raw,now,receipt,key)
    png = render(batch,font,profile)
    mobile = render_mobile(batch,font,profile)
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    meta={"schema":1,"renderer":"local-pillow","sender_invoked":False,"image_sha256":hashlib.sha256(png).hexdigest(),
          "mobile_sha256":hashlib.sha256(mobile).hexdigest(),
          "output_kind":"OFFLINE_FIXTURE" if batch["kind"]=="fixture" else "LIVE_PREVIEW_NOT_SENT",**batch}
    for name,data in (("preview.png",png),("mobile.png",mobile),("sources.json",json.dumps(meta,ensure_ascii=False,indent=2).encode("utf-8")+b"\n")):
        with (out/name).open("xb") as f:
            f.write(data)
    return meta


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--font",type=Path,required=True)
    p.add_argument("--visual-profile",type=Path)
    p.add_argument("--research-receipt",type=Path)
    p.add_argument("--research-auth-key",type=Path)
    a=p.parse_args()
    try:
        os.umask(0o077)
        raw=json.loads(read_plain(a.report))
        receipt=json.loads(read_plain(a.research_receipt)) if a.research_receipt else None
        key=private_secret(a.research_auth_key) if a.research_auth_key else None
        create(raw,a.font,local_profile(a.visual_profile),a.out,datetime.now(timezone.utc),receipt,key)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        p.exit(2,f"Render refused ({type(exc).__name__}). Check report, font, profile and use a fresh output directory.\n")
    print("Preview PNG and source manifest saved. No network or delivery actions.")


if __name__=="__main__":
    main()
