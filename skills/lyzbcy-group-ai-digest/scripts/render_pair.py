"""Validate one research batch and build two linked private previews, offline."""
import argparse
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from render_board import pointer
from render_radial import batch_header, field, private_secret, public_source, read_plain, timestamp
from pair_layout import render, visuals


def fields(data, **limits):
    return {name: field(data[name], limit, name) for name, limit in limits.items()}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def normalize(raw, now, receipt=None, key=None):
    header = batch_header(raw, now, receipt, key)
    cutoff = timestamp(header["as_of"])
    boards = raw["boards"]
    require(isinstance(boards, list) and 1 <= len(boards) <= 2, "expected 1–2 boards")
    seen, actions, mapped, lead = set(), set(), [], None
    normalized = []
    for side, board in enumerate(boards):
        b = fields(board, platform=12, metric=12)
        scope = board["scope"]
        require(scope in ("original", "sample"), "specify original or sample")
        observed = timestamp(board["observed_at"])
        require(timedelta(0) <= cutoff-observed < timedelta(hours=24), "stale board")
        identity = (b["platform"], b["metric"])
        require(identity not in seen, "duplicate board")
        seen.add(identity)
        b.update(scope=scope, observed_at=observed.astimezone(cutoff.tzinfo).isoformat(),
                 evidence_ref=pointer(board["evidence_ref"]))
        rows = board["entries"]
        require(isinstance(rows, list) and 1 <= len(rows) <= 12, "expected 1–12 entries per board")
        entries = []
        for row in rows:
            item = fields(row, area=5, title=20, fact=23, publisher=14)
            url = public_source(row["url"])
            require(row["verified"] is True, "unverified original")
            require(url not in seen and item["title"].casefold() not in seen, "duplicate article")
            seen.update([url, item["title"].casefold()])
            event = timestamp(row["event_at"])
            require(event <= observed and cutoff-event < timedelta(hours=24), "event outside window")
            item.update(url=url, verified=True, event_at=event.isoformat())
            sort_key, other = ("rank", "value") if scope == "original" else ("value", "rank")
            n = row[sort_key]
            require(type(n) is int and other not in row, "rank/value mismatch")
            if scope == "original":
                require(1 <= n <= 999 and all(r["rank"] != n for r in entries), "invalid original rank")
            else:
                require(0 <= n <= 999999999, "invalid metric")
            item[sort_key] = n
            if "focus" in row:
                f = row["focus"]
                detail = fields(f, change=17, condition=17, impact=17)
                people = f["people"]
                require(isinstance(people, list) and 1 <= len(people) <= 3, "expected 1–3 audiences")
                branches = []
                for person in people:
                    leaf = fields(person, who=12, context=20, action=20)
                    require(leaf["who"] not in [v["who"] for v in branches], "duplicate audience")
                    require(leaf["action"] not in actions, "replace repeated action with a specific step")
                    actions.add(leaf["action"])
                    branches.append(leaf)
                item["focus"] = dict(detail, people=branches)
            entries.append(item)
        entries.sort(key=lambda r: r[sort_key], reverse=scope == "sample")
        for index, item in enumerate(entries, 1):
            position = item.get("rank", index)
            item["label"] = ("左榜" if side == 0 else "右榜") + f" {position:02d}"
            if "focus" in item:
                mapped.append(item)
                if item["url"] == raw["light"]["url"]:
                    lead = item
        normalized.append(dict(b, entries=entries))
    require(1 <= len(mapped) <= 8 and lead is not None, "light must point to one of 1–8 mapped stories")
    light = fields(raw["light"], hook=6, punch=6, aside=10, question=10, question_end=10,
                   before=12, result=12, after=12, contrast=12, limit=31, takeaway=17, action=26)
    light.update(url=lead["url"], label=lead["label"], publisher=lead["publisher"])
    return dict(header, boards=normalized, light=light, actions=len(actions))


def sequence(issue, state):
    require(state in ("new", "deep-seen", "both-seen", "unknown"), "check prior delivery")
    if state in ("unknown", "both-seen"):
        return []
    light = issue["light"]
    steps = [light["hook"] + light["punch"], "01-light.svg"]
    if state == "deep-seen":
        return steps + [light["action"] + " 之前的大图看" + light["label"] + "。"]
    return steps + [light["takeaway"] + " 下一张看" + light["label"] + "。", "02-deep.svg"]


def create(raw, out, now, state="unknown", profile=None, receipt=None, key=None):
    issue = normalize(raw, now, receipt, key)
    images = render(issue, visuals(profile))
    manifest = dict(issue, preview_only=True, prior=state, sequence=sequence(issue, state),
                    sha256={name: hashlib.sha256(data).hexdigest() for name, data in images.items()})
    out.mkdir(mode=0o700, exist_ok=False)
    for name, data in images.items():
        (out/name).write_bytes(data)
    (out/"sources.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "out", "visual-profile", "research-receipt", "research-auth-key"):
        p.add_argument("--"+name, type=Path, required=name in ("report", "out"))
    p.add_argument("--prior", default="unknown", choices=("new", "deep-seen", "both-seen", "unknown"))
    a = p.parse_args()
    os.umask(0o077)
    try:
        receipt = json.loads(read_plain(a.research_receipt)) if a.research_receipt else None
        key = private_secret(a.research_auth_key) if a.research_auth_key else None
        create(json.loads(read_plain(a.report)), a.out, datetime.now(timezone.utc),
               a.prior, a.visual_profile, receipt, key)
    except (ValueError, TypeError, OSError, KeyError, AttributeError, OverflowError) as exc:
        p.exit(2, f"Pair refused ({type(exc).__name__}). Check source, time, receipt, lengths and profile.\n")
    print("Private SVG previews and sources.json created. No delivery.")


if __name__ == "__main__":
    main()
