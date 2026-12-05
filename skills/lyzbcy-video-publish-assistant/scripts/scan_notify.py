"""Notify the operator once for a live scan gate via a private WeCom webhook."""
import argparse
import json
import re
import urllib.request
from pathlib import Path

CONFIG = Path.home() / ".config/laoyu-video-publish/scan-notify.json"
PATTERN = r"https://qyapi\.weixin\.qq\.com/cgi-bin/webhook/send\?key=[A-Za-z0-9-]+"


def resolve_webhook(config=CONFIG):
    settings = json.loads(config.read_text(encoding="utf-8-sig"))
    source = Path(settings["webhook_source_file"])
    matches = set(re.findall(PATTERN, source.read_text(encoding="utf-8-sig")))
    if len(matches) != 1:
        raise ValueError("Private webhook source must identify exactly one WeCom URL")
    return matches.pop()


def notify(run_dir, gate_id, platform, stage, title, *, opener=urllib.request.urlopen, config=CONFIG):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", gate_id):
        raise ValueError("gate_id must be a stable safe identifier")
    run_dir.mkdir(parents=True, exist_ok=True)
    receipt = run_dir / ("scan-notify-" + gate_id + ".json")
    url = resolve_webhook(config)
    message = f"【捞鱼多平台视频发布】{platform} / {stage}\n作品：{title}\n请到电脑前，在当前原生验证窗口扫码。二维码可能过期，到场后可刷新同一验证窗口。"
    payload = json.dumps({"msgtype": "text", "text": {"content": message}}, ensure_ascii=False).encode("utf8")
    try:
        with receipt.open("x", encoding="utf8") as file:
            json.dump({"status":"attempted", "platform":platform, "stage":stage}, file, ensure_ascii=False)
    except FileExistsError:
        return "existing_receipt"
    try:
        req = urllib.request.Request(url, data=payload, headers={"Content-Type":"application/json"})
        with opener(req, timeout=15) as response:
            result = json.loads(response.read())
        status = "sent" if result.get("errcode") == 0 else "rejected"
    except Exception:
        status = "unknown_delivery"
    receipt.write_text(json.dumps({"status":status,"platform":platform,"stage":stage}, ensure_ascii=False), encoding="utf8")
    return status


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir",type=Path,required=True)
    parser.add_argument("--gate-id",required=True)
    parser.add_argument("--platform",required=True)
    parser.add_argument("--stage",required=True)
    parser.add_argument("--title",required=True)
    args=parser.parse_args()
    try:
        status=notify(args.run_dir,args.gate_id,args.platform,args.stage,args.title)
        print(status)
        raise SystemExit(0 if status in ("sent","existing_receipt") else 1)
    except (OSError,ValueError,KeyError):
        raise SystemExit("Scan notification configuration unavailable; inspect private source locally")
