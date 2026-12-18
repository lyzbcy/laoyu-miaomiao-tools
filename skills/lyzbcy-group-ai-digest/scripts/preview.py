"""Build private-configured, source-auditable drafts; no outbound or write operations."""
import argparse
import datetime as dt
import ipaddress
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def stamp(s):
    value = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if value.utcoffset() is None:
        raise ValueError("需要带时区的时间")
    return value


def clean(s, limit=240):
    if not isinstance(s, str) or not s.strip() or len(s) > limit or any(ord(c) < 32 for c in s):
        raise ValueError("文本为空、过长或包含控制符")
    return s.strip()


def labels(v):
    if not isinstance(v, list) or not v:
        raise ValueError("标签需为非空数组")
    return {clean(x, 45).lower() for x in v}


def goodurl(url, hosts):
    try:
        u = urlsplit(clean(url, 1024))
        h = u.hostname or ""
        if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}", h) or h.endswith((".local", ".internal", ".localhost", ".test", ".invalid")):
            return False
        try:
            ipaddress.ip_address(h)
            return False
        except ValueError:
            pass
        return (u.scheme == "https" and u.netloc == h and h in hosts and u.path not in ("", "/")
                and not any(c in url for c in ("?", "#", "\\", " ")))
    except (TypeError, ValueError):
        return False


def build(cfg, items, now):
    if now.utcoffset() is None or cfg["version"] != 1 or not isinstance(items, list):
        raise ValueError("输入格式无效")
    hosts = labels(cfg["publisher_hosts"])
    if not isinstance(cfg["groups"], list) or not cfg["groups"]:
        raise ValueError("没有组配置")
    out, slots = [], set()
    for group in cfg["groups"]:
        slot = clean(group["slot"], 32)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slot) or slot in slots:
            raise ValueError("本地分组代号重复或无效")
        slots.add(slot)
        interests = labels(group["interests"])
        footer = group["footer"]
        if not isinstance(footer, list) or not footer:
            raise ValueError("缺少署名行")
        footer = [clean(x) for x in footer]
        prefix = clean(group["prefix"], 12)
        seen = group.get("already_sent", [])
        if not isinstance(seen, list) or not all(isinstance(x, str) for x in seen):
            raise ValueError("已发布列表格式无效")
        seen = set(seen)
        candidates = []
        for i in items:
            if not isinstance(i, dict) or i.get("verified") is not True or not goodurl(i.get("url"), hosts):
                continue
            t = stamp(i["event_at"])
            score = len(interests & labels(i["tags"]))
            if not score or not dt.timedelta(0) <= now - t < dt.timedelta(hours=24):
                continue
            candidates.append((score, t, i["url"], i))
        body, sources, titles = [], [], set()
        for _, t, url, i in sorted(candidates, key=lambda row: (-row[0], -row[1].timestamp(), row[2])):
            title = clean(i["title"], 85)
            if url in seen or title.casefold() in titles:
                continue
            seen.add(url)
            titles.add(title.casefold())
            body.append(f"{title}：{clean(i['change'])}\n可以试试：{clean(i['action'])}\n原文：{url}")
            sources.append({"title":title, "event_at":t.isoformat(), "discovered":clean(i["discovered"], 80), "primary":url})
            if len(body) == 2:
                break
        text = (prefix + " 今日 AI 看点：\n\n" + "\n\n".join(body) + "\n\n" + "\n".join(footer)) if body else ""
        out.append(dict(slot=slot, status="preview" if body else "skip", text=text, sources=sources))
    return {"mode":"preview-only", "as_of":now.isoformat(), "previews":out}


def locate_private(path):
    p = path.expanduser().resolve(strict=True)
    if not p.is_file() or any((parent / ".git").exists() for parent in p.parents) or Path(__file__).resolve().parents[1] in p.parents:
        raise ValueError("请将群配置保存在技能目录和 Git 仓库之外")
    return p


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--items", type=Path, required=True)
    parser.add_argument("--as-of")
    a = parser.parse_args()
    try:
        cfg = json.loads(locate_private(a.config).read_text(encoding="utf8"))
        items = json.loads(a.items.read_text(encoding="utf8"))
        result = build(cfg, items, stamp(a.as_of) if a.as_of else dt.datetime.now(dt.timezone.utc))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        parser.exit(2, "未生成草稿：请检查仓库外配置、必填字段和带时区的时间。\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
