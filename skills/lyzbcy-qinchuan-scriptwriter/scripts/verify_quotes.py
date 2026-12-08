# -*- coding: utf-8 -*-
"""
勤川 skill 公开内容检查 + 样张统计脚本
用法：
  1) 公开内容检查：python verify_quotes.py lint            （检查包内是否混入公司标识、本机路径、剧本出处标注或"原文摘录"字样）
  2) 样张统计：    python verify_quotes.py stat "样张.md"    （统计△行/台词行比例与净字数）
基准：SKILL.md 量化基准 —— 集均 934-1491 字，△:台词 ≈ 1.2-1.5:1

本 skill 的示例全部是重构示例，不提供"到原文库里逐字验真"的功能：
公开包不依赖、也不携带任何已投产剧本的原文。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)

# (标签, 正则)。清单内任一文件命中一条即判定公开包不干净。
RULES = [
    ("公司或内部平台标识", r"微盛|wshoto"),
    ("公司归属表述", r"公司编剧|公司内部|公司原作|公司素材"),
    ("本机绝对路径", r"(?<![A-Za-z])[A-Za-z]:[\\/][^\s\"'`|)）]{3,}|/(?:Users|home)/[^\s/\"'`]+"),
    ("剧本出处标注", r"《[^《》]{1,20}》\s*第?\d+|[（(][^（）()·]{1,12}·\s?\d+\s?集|·\s?\d+-\d+\s?集"),
    ("原文摘录表述", r"原文逐字|逐字摘录|逐字可查|原文例句"),
]


def manifest():
    """从 SKILL.md frontmatter 读 metadata.files。"""
    with open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"^---\s*\n(.*?)\n---\s*$", text, re.S | re.M)
    if not m:
        return []
    files, inside = [], False
    for line in m.group(1).splitlines():
        if re.match(r"^\s{2}files:\s*$", line):
            inside = True
            continue
        em = re.match(r"^\s+-\s+(\S+)\s*$", line)
        if inside and em:
            files.append(em.group(1))
        elif inside:
            inside = False
    return files


def lint():
    findings = []
    for rel in manifest():
        if os.path.normpath(rel) == os.path.normpath("scripts/verify_quotes.py"):
            continue  # 检查脚本自身含有规则字样，不参与扫描
        path = os.path.join(SKILL_DIR, rel)
        if not os.path.isfile(path):
            findings.append((rel, 0, "清单里的文件不存在"))
            continue
        with open(path, encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                for label, pattern in RULES:
                    if re.search(pattern, line):
                        findings.append((rel, number, label))
    if findings:
        for rel, number, label in findings:
            print(f"FAIL | {rel}:{number} | {label}")
        print(f"FAIL | 共 {len(findings)} 处；公开包只能放重构示例")
        return 1
    print("PASS | 公开内容检查：未发现公司标识、本机路径、剧本出处标注或原文摘录表述")
    return 0


def stat_episode(filename):
    started = False
    lines = []
    with open(filename, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s == "第一集" or (re.match(r"^第[一二三四五六七八九十百\d]+集$", s) and not started):
                started = True
                continue
            if started and (s.startswith("（第") and s.endswith("完）")):
                break
            if started and s:
                lines.append(s)
    delta = [l for l in lines if l.startswith("△")]
    dialog = [l for l in lines if re.match(r"^[\u4e00-\u9fa5A-Za-z]+（?.*?[）)]?：", l) and not l.startswith(("场", "人物"))]
    body = [l for l in lines if not l.startswith(("场", "人物："))]
    n_d, n_t = len(delta), len(dialog)
    chars = sum(len(x) for x in body)
    ratio = n_d / n_t if n_t else 0
    print(f"△行:{n_d}  台词行:{n_t}  比例:{ratio:.2f}:1  净字数:{chars}")
    print(f"基准校验: 字数{'PASS' if 934 <= chars <= 1491 else 'FAIL'}(934-1491)  比例{'PASS' if 1.2 <= ratio <= 1.5 else 'WARN'}(1.2-1.5)")
    return 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "lint":
        sys.exit(lint())
    elif mode == "stat":
        sys.exit(stat_episode(sys.argv[2]))
    else:
        print(__doc__)
