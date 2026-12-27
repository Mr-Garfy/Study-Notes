#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统计笔记里的写作习惯（只读，不改任何文件）。

用途：把“用户喜欢用英文逗号”这类判断变成有数字支撑的结论，
结果写进 DSHUserMemory（用户习惯记忆），而不是凭感觉。

统计范围默认只算“正文”（代码块之外），因为代码里的符号天然是英文的。

用法：
    python DSHCode/scripts/habit_scan.py
    python DSHCode/scripts/habit_scan.py Git.md Linux/Linux.md
    python DSHCode/scripts/habit_scan.py --report DSHUserMemory/证据-标点统计.txt
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

EXCLUDE_PARTS = {"Bak", ".git", "DshExclusive", "DSHCode", "DSHMemory", "DSHUserMemory"}
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# (名称, 英文写法, 中文写法)
PAIRS = [
    ("逗号", ",", "，"),
    ("句号", ".", "。"),
    ("分号", ";", "；"),
    ("冒号", ":", "："),
    ("问号", "?", "？"),
    ("感叹号", "!", "！"),
    ("左括号", "(", "（"),
    ("右括号", ")", "）"),
    ("双引号", '"', "”"),
]


def find_root() -> Path:
    """定位工作区根目录（结构见 backup.py 里的说明，三级兜底）。"""
    here = Path(__file__).resolve()
    for cand in here.parents:
        if (cand / "Bak").is_dir():
            return cand
    for cand in here.parents:
        if (cand / "DshExclusive").is_dir():
            return cand
    for cand in here.parents:
        if (cand / "00-项目说明.md").is_file() or (cand / "Git.md").is_file():
            return cand
    raise SystemExit("找不到工作区根目录：往上没有 Bak/、DshExclusive/ 或 00-项目说明.md")


ROOT = find_root()


def is_excluded(rel: Path) -> bool:
    if rel.name == "00-项目说明.md":
        return True
    return any(part in EXCLUDE_PARTS for part in rel.parts)


def split_prose(text: str) -> tuple[list[str], list[str]]:
    """把正文和代码块分开返回。"""
    prose, code = [], []
    inside = False
    for line in text.splitlines():
        if FENCE_RE.match(line):
            inside = not inside
            continue
        (code if inside else prose).append(line)
    return prose, code


def collect(paths: list[str]) -> list[Path]:
    if paths:
        found = []
        for item in paths:
            p = Path(item)
            if not p.is_absolute():
                p = ROOT / p
            if p.is_dir():
                found.extend(sorted(x for x in p.rglob("*.md") if x.is_file()))
            elif p.is_file():
                found.append(p)
        return found
    return sorted(
        (p for p in ROOT.rglob("*.md")
         if p.is_file() and not is_excluded(p.relative_to(ROOT))),
        key=lambda p: p.relative_to(ROOT).as_posix(),
    )


def analyze_file(path: Path) -> dict:
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    prose, code = split_prose(text)
    body = "\n".join(prose)

    counts = Counter()
    for name, en, zh in PAIRS:
        if name == "双引号":
            counts["引号_英文"] = body.count(en) // 2
            counts["引号_中文"] = body.count("“")
        else:
            counts[f"{name}_英文"] = body.count(en)
            counts[f"{name}_中文"] = body.count(zh)

    counts["顿号"] = body.count("、")
    counts["省略号_中文"] = body.count("…")
    counts["省略号_英文"] = body.count("...")
    counts["破折号_中文"] = body.count("——")
    counts["破折号_英文"] = body.count("--")

    # 行尾标点
    endings = Counter()
    for line in prose:
        stripped = line.rstrip()
        if not stripped:
            continue
        if stripped.endswith("。"):
            endings["。"] += 1
        elif stripped.endswith((".", "!", "?")):
            endings["英文标点"] += 1
        elif stripped.endswith(("，", ",", "、", "；")):
            endings["逗号类"] += 1
        else:
            endings["无标点"] += 1

    # 中英文之间加不加空格
    gap_with_space = len(re.findall(r"[\u4e00-\u9fff] +[A-Za-z]", body))
    gap_without_space = len(re.findall(r"[\u4e00-\u9fff][A-Za-z]", body))

    # 术语大小写
    linux_caps = len(re.findall(r"\bLinux\b", body))
    linux_low = len(re.findall(r"\blinux\b", body))
    git_caps = len(re.findall(r"\bGit\b", body))
    git_low = len(re.findall(r"\bgit\b", body))

    return {
        "path": path.relative_to(ROOT).as_posix(),
        "prose_lines": len([x for x in prose if x.strip()]),
        "code_lines": len(code),
        "counts": counts,
        "endings": endings,
        "gap": (gap_with_space, gap_without_space),
        "terms": (linux_caps, linux_low, git_caps, git_low),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="统计笔记的写作/标点习惯（只读）")
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--report", help="把结果另存为 UTF-8 文件")
    args = parser.parse_args()

    files = collect(args.paths)
    if not files:
        print("没有找到笔记")
        return 0

    rows = [analyze_file(p) for p in files]
    total = Counter()
    for row in rows:
        total.update(row["counts"])
        total.update({f"行尾_{k}": v for k, v in row["endings"].items()})

    lines: list[str] = []

    def emit(text: str = "") -> None:
        lines.append(text)
        print(text)

    emit(f"统计时间：{__import__('datetime').datetime.now():%Y-%m-%d %H:%M}")
    emit(f"统计范围：{len(rows)} 篇笔记的正文（不含代码块）")
    emit("")
    emit("一、标点：英文 vs 中文 总览")
    emit(f"{'项目':<10}{'英文写法':>10}{'中文写法':>10}   倾向")
    emit("-" * 46)
    for name, en, zh in PAIRS:
        e = total.get(f"{name}_英文", 0)
        c = total.get(f"{name}_中文", 0)
        if name == "双引号":
            e, c = total.get("引号_英文", 0), total.get("引号_中文", 0)
        if e == 0 and c == 0:
            continue
        tilt = "英文" if e > c * 1.5 else ("中文" if c > e * 1.5 else "混用")
        emit(f"{name:<10}{e:>10}{c:>10}   {tilt}")
    emit(f"{'顿号':<10}{'-':>10}{total.get('顿号', 0):>10}   （中文专用）")
    emit(f"{'省略号':<10}{total.get('省略号_英文', 0):>10}{total.get('省略号_中文', 0):>10}   "
         f"{'英文' if total.get('省略号_英文', 0) > total.get('省略号_中文', 0) else '中文'}")
    emit("")

    emit("二、行尾标点")
    total_lines = sum(total.get(f"行尾_{k}", 0) for k in ("。", "英文标点", "逗号类", "无标点"))
    for key in ("。", "英文标点", "逗号类", "无标点"):
        value = total.get(f"行尾_{key}", 0)
        pct = value / total_lines * 100 if total_lines else 0
        emit(f"  结尾是 {key:<6} {value:>5} 行  ({pct:5.1f}%)")
    emit("")

    emit("三、中英文之间是否加空格")
    with_space = sum(row["gap"][0] for row in rows)
    without = sum(row["gap"][1] for row in rows)
    emit(f"  中文+空格+英文：{with_space} 处；中文+英文紧贴：{without} 处")
    emit("")

    emit("四、术语大小写")
    lc = sum(row["terms"][0] for row in rows)
    ll = sum(row["terms"][1] for row in rows)
    gc = sum(row["terms"][2] for row in rows)
    gl = sum(row["terms"][3] for row in rows)
    emit(f"  Linux {lc} 次 / linux {ll} 次      Git {gc} 次 / git {gl} 次")
    emit("")

    emit("五、分文件明细（正文行数 / 逗号 英:中 / 句号 英:中 / 行尾无标点占比）")
    emit("-" * 78)
    for row in rows:
        c = row["counts"]
        end_total = sum(row["endings"].values()) or 1
        none_pct = row["endings"].get("无标点", 0) / end_total * 100
        emit(f"{row['path']:<42}{row['prose_lines']:>5} 行  "
             f"{c.get('逗号_英文', 0):>3}:{c.get('逗号_中文', 0):<3}  "
             f"{c.get('句号_英文', 0):>3}:{c.get('句号_中文', 0):<3}  "
             f"{none_pct:5.1f}%")
    emit("")
    emit("说明：代码块不参与统计；表格行计入正文；数字仅供参考，结论请结合原文句式判断。")

    if args.report:
        report = Path(args.report)
        if not report.is_absolute():
            report = ROOT / report
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n已写入：{report.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
