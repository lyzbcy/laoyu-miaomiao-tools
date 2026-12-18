"""Self-contained SVG layouts. Text is escaped, images are private local PNGs."""
import base64
import html
import io
import json
import unicodedata
from pathlib import Path

from PIL import Image
from render_radial import field, model_caption, read_plain

INK, PAPER, GOLD = "#102f37", "#fff9ec", "#ffce78"
GREEN, RUST, DIM = "#00655d", "#a9372b", "#415b62"
COLORS = (GREEN, "#46589c", "#99451c", "#8a3a68", RUST, "#275c8f", "#645095", "#426828")


def visuals(path):
    if path is None:
        return {}
    p = path.expanduser().absolute()
    if p.resolve() != p or any((q/".git").exists() for q in p.parents) or Path(__file__).resolve().parents[1] in p.parents:
        raise ValueError("keep visual profile private and outside the skill")
    obj = json.loads(read_plain(p))
    images = {"hero", "logo", "pointer", "sticker", "center"}
    if not isinstance(obj, dict) or set(obj) - images - {"brand", "credit", "caption"}:
        raise ValueError("unsupported visual fields")
    result = {}
    for k, v in obj.items():
        if k not in images:
            result[k] = field(v, {"brand": 7, "credit": 14, "caption": 5}[k], k)
            continue
        name = field(v, 120, k)
        if Path(name).name != name or not name.endswith(".png"):
            raise ValueError("provide sibling PNG files")
        data = read_plain(p.parent/name, 8_000_000)
        with Image.open(io.BytesIO(data)) as im:
            if im.format != "PNG" or max(im.size) > 3000 or (k == "hero" and im.width != im.height):
                raise ValueError("expected PNG up to 3000 px and a square cover")
            im.verify()
        result[k] = base64.b64encode(data).decode("ascii")
    if ("pointer" in result and "hero" not in result) or ("hero" in result and "credit" not in result):
        raise ValueError("pointer requires portrait and portrait requires credit")
    return result


class Canvas:
    def __init__(self, w, h, profile):
        self.profile = profile
        self.parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
                      '<style>text{font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif}</style>']
        self.rect(0, 0, w, h, PAPER)

    def rect(self, x, y, w, h, color, r=0):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>')

    def text(self, x, y, value, size, width, color=INK, weight=550, anchor="start"):
        units = sum(1.01 if unicodedata.east_asian_width(ch) in ("W", "F") else
                    0.35 if ch == " " else 0.7 if ch.isdigit() else 0.92 for ch in str(value))
        size = min(size, int(width/units))
        if size < 24:
            raise ValueError("shorten this line before rendering")
        self.parts.append(f'<text x="{x}" y="{y}" data-max="{width}" text-anchor="{anchor}" font-size="{size}" '
                          f'font-weight="{weight}" fill="{color}">{html.escape(str(value))}</text>')

    def line(self, d, color, width):
        self.parts.append(f'<path d="{d}" stroke="{color}" stroke-width="{width}" fill="none" stroke-linecap="round"/>')

    def pic(self, name, x, y, size):
        if name in self.profile:
            self.parts.append(f'<image x="{x}" y="{y}" width="{size}" height="{size}" '
                              f'href="data:image/png;base64,{self.profile[name]}"/>')

    def save(self):
        return ("".join(self.parts)+"</svg>").encode("utf8")


def cover(issue, profile):
    l = issue["light"]
    c = Canvas(1200, 1500, profile)
    t = c.text
    c.rect(0, 0, 1200, 1200, INK)
    if "hero" in profile:
        c.pic("hero", 0, 0, 1200)
        c.pic("pointer", 524, 21, 254)
        if "pointer" in profile and "caption" in profile:
            c.rect(545, 236, 166, 56, GOLD, 28)
            t(628, 275, profile["caption"], 30, 155, INK, 750, "middle")
        t(1150, 1158, profile["credit"], 24, 365, PAPER, 600, "end")
    else:
        # A neutral illustration of a clue under a magnifying glass.
        c.rect(685, 200, 430, 600, "#f6e6c7", 24)
        for j, w in enumerate([295, 225, 315, 190, 295]):
            c.rect(741, 282+j*96, w, 23, "#b3a994", 10)
        c.line("M929 628 L1094 855", GOLD, 56)
        c.rect(678, 355, 328, 328, "#215762", 164)
        c.line("M842 366 A153 153 0 1 0 843 366", GOLD, 20)
        t(842, 600, "?", 220, 235, PAPER, 750, "middle")
    c.pic("logo", 43, 37, 78)
    t(130 if "logo" in profile else 55, 88, profile.get("brand", "今日看点")+"  /  AI 轻读", 30, 380, PAPER, 700)
    c.line("M55 135 H490", GOLD, 2)
    t(49, 264, l["hook"], 98, 525, PAPER, 800)
    t(49, 409, l["punch"], 98, 525, GOLD, 800)
    t(55, 491, l["aside"], 39, 412, PAPER)
    c.line("M56 553 H435", "#94ada9", 2)
    for k, y in [("question", 635), ("question_end", 702)]:
        t(53, y, l[k], 45, 405, PAPER, 700)
    t(55, 775, "来源  /  "+l["publisher"], 28, 405, GOLD)
    for k, y, size, color in [("before", 878, 33, PAPER), ("result", 943, 40, GOLD),
                              ("after", 1043, 31, PAPER), ("contrast", 1106, 36, GOLD)]:
        t(53, y, l[k], size, 389 if y < 1000 else 351, color, 660)
    t(55, 1270, l["limit"], 33, 1085)
    t(53, 1350, l["takeaway"], 48, 877, RUST, 750)
    t(55, 1414, l["action"], 33, 884)
    status = "未联网，合成演练" if issue["kind"] == "fixture" else "本地预览"
    t(55, 1470, f'{issue["date"]}  · 深读版{l["label"]} · {status} · AI 生成请甄别', 24, 900, DIM)
    c.pic("sticker", 966, 1289, 170)
    return c.save()


def deep(issue, profile):
    boards = issue["boards"]
    rows = [item for b in boards for item in b["entries"]]
    focus = [item for item in rows if "focus" in item]
    shades = {v["url"]: COLORS[i] for i, v in enumerate(focus)}
    top = 624 + 78 * max(len(b["entries"]) for b in boards)
    levels = (len(focus)+1)//2
    height = top + 500*levels + 260
    c = Canvas(3800, height, profile)
    t = c.text
    c.rect(0, 0, 3800, 215, INK)
    c.pic("logo", 63, 25, 160)
    t(245 if "logo" in profile else 64, 133, profile.get("brand", "社群简报"), 53, 403, PAPER, 700)
    t(700, 145, "今日 AI 热点地图", 95, 960, PAPER, 800)
    t(1760, 137, f'{len(rows)} 条报道     {len(focus)} 件重点     {issue["actions"]} 个行动建议', 58, 1210, GOLD, 700)
    t(3730, 136, issue["date"], 63, 643, PAPER, 700, "end")
    for i, b in enumerate(boards):
        x = 65 + i*1900
        col = (GREEN, RUST)[i]
        original = b["scope"] == "original"
        kind = "原榜" if original else "选文按数值排序"
        t(x, 310, ("左榜" if not i else "右榜")+"   "+b["platform"]+"  /  "+b["metric"], 46, 1050, col, 750)
        t(x+1760, 307, kind+"   "+b["observed_at"].replace("T", " ")[:16], 32, 689, DIM, 550, "end")
        c.line(f"M{x} 345 h1760", col, 4)
        for dx, label in [(14, "位次"), (160, "领域"), (370, "事件"), (973, "事实与条件")]:
            t(x+dx, 399, label, 31, 375, DIM)
        t(x+1754, 399, "榜源" if original else "数值", 31, 110, DIM, 550, "end")
        for j, item in enumerate(b["entries"]):
            y = 460+78*j
            accent = shades.get(item["url"], DIM)
            if "focus" in item:
                c.rect(x, y-45, 1764, 67, ("#e2f1e8", "#ffecdb")[i], 8)
                c.rect(x, y-45, 9, 67, accent)
            t(x+17, y, item["label"].split()[-1], 36, 105, accent, 750)
            t(x+160, y, item["area"], 34, 185, col)
            t(x+370, y, item["title"], 35, 575, INK, 700)
            t(x+973, y, item["fact"], 31, 598, DIM)
            t(x+1754, y, "平台" if original else item["value"], 31, 165, col, 650, "end")
    if len(boards) == 1:
        t(2820, 510, "本期仅纳入一个可核实的榜单", 44, 1250, DIM, 550, "middle")
    t(65, top-112, "各榜独立排序，选文位次仅限本期样本。底色标记下方重点。采集时区 "+issue["as_of"][-6:], 34, 3550, DIM)
    c.line(f"M65 {top-65} H3735", INK, 4)
    t(65, top+18, "谁会用到？", 58, 650, INK, 780)
    t(3730, top+15, "从中心沿彩线向外读     事件与条件   →   可能影响   →   人群与场景   →   试一试", 39, 2410, INK, 600, "end")
    mid = top+75+250*levels
    for j, item in enumerate(focus):
        side = -1 if j < levels else 1
        idx = j % levels
        count = levels if side < 0 else len(focus)-levels
        y = mid + (idx-(count-1)/2)*500
        def x(offset):
            return 1900+side*offset
        f = item["focus"]
        col = shades[item["url"]]
        c.line(f'M1900 {mid} C{x(180)} {mid} {x(110)} {y} {x(270)} {y} H{x(940)}', col, 15)
        def topic(dy, label, size, color, weight=560):
            t(x(601), y+dy, label, size, 642, color, weight, "middle")
        topic(-145, item["label"]+"   /   "+item["area"], 36, col, 700)
        topic(-45, item["title"], 44, col, 780)
        topic(60, f["change"], 33, INK)
        topic(111, f["condition"], 33, INK)
        topic(179, "可能影响 · "+f["impact"], 33, col, 700)
        for k, leaf in enumerate(f["people"]):
            h = y + (k-(len(f["people"])-1)/2)*158
            c.line(f'M{x(940)} {y} C{x(1000)} {y} {x(990)} {h} {x(1050)} {h} H{x(1825)}', col, 6)
            t(x(1435), h-19, leaf["who"], 37, 745, col, 750, "middle")
            t(x(1435), h+44, leaf["context"], 32, 745, INK, 550, "middle")
            t(x(1435), h+89, "试试 · "+leaf["action"], 32, 755, col, 650, "middle")
    c.rect(1755, mid-145, 290, 290, GOLD, 145)
    if "center" in profile:
        c.pic("center", 1765, mid-135, 270)
    else:
        t(1900, mid+26, "AI", 88, 240, INK, 800, "middle")
    c.rect(0, height-113, 3800, 113, INK)
    t(70, height-42, model_caption(issue), 33, 2180, PAPER)
    t(3730, height-42, profile.get("brand", "")+"   /   AI 生成，影响与建议请注意甄别", 35, 1330, GOLD, 600, "end")
    return c.save()


def render(issue, profile):
    return {"01-light.svg": cover(issue, profile), "02-deep.svg": deep(issue, profile)}
