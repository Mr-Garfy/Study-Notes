#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""草稿工作流：源文件不动 → 改草稿 → 看 git 风格差异 → 确认后再写回。

子命令：
    new    <源文件>                        按源文件复制出一份草稿
    diff   <源文件> <草稿>                  以 git 风格显示差异（- 删除 / + 新增 / 空 未动）
    apply  <源文件> <草稿> [--yes]          确认后写回源文件（先自动备份源文件）
    list                                    列出 drafts/ 里的草稿及其状态

设计要点：
    * 起草时把源文件的 SHA-256 记进 drafts/drafts.json；
    * apply 时比对指纹，源文件在起草后被改过就拒绝写入，避免覆盖掉你的手动修改。
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path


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
# 工具目录直接按脚本自身位置推断：<...>/DSHCode/scripts/draft.py -> <...>/DSHCode
DSHCODE = Path(__file__).resolve().parents[1]
DRAFTS = DSHCODE / "drafts"
BACKUPS = DSHCODE / "backups"
META_FILE = DRAFTS / "drafts.json"

# 终端里的颜色；输出被重定向时自动关闭
COLORS = {
    "hunk": "\033[36m",
    "add": "\033[32m",
    "del": "\033[31m",
    "head": "\033[1m",
    "reset": "\033[0m",
}


# ---------------------------------------------------------------- 小工具

def make_stamp(now: datetime | None = None) -> str:
    now = now or datetime.now()
    return f"{now.year}.{now.month}.{now.day};{now.hour:02d}.{now.minute:02d}"


def file_stamp(now: datetime | None = None) -> str:
    """文件名里不能带分号，换成短横线：2026.11.8-11.30"""
    return make_stamp(now).replace(";", "-")


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def resolve_path(text: str) -> Path:
    path = Path(text)
    return path if path.is_absolute() else (ROOT / path)


def sha256_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_text(path: Path) -> str:
    # utf-8-sig 会自动吃掉 BOM；遇到坏字节不中断，用替换符顶上
    return path.read_bytes().decode("utf-8-sig", errors="replace")


def load_meta() -> dict:
    if META_FILE.is_file():
        try:
            return json.loads(META_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_meta(meta: dict) -> None:
    DRAFTS.mkdir(parents=True, exist_ok=True)
    META_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def paint(line: str, use_color: bool) -> str:
    if not use_color:
        return line
    if line.startswith(("---", "+++")):
        return COLORS["head"] + line + COLORS["reset"]
    if line.startswith("@@"):
        return COLORS["hunk"] + line + COLORS["reset"]
    if line.startswith("+"):
        return COLORS["add"] + line + COLORS["reset"]
    if line.startswith("-"):
        return COLORS["del"] + line + COLORS["reset"]
    return line


def diff_stats(old_lines: list[str], new_lines: list[str]) -> tuple[int, int, int, list[tuple]]:
    """返回（新增行数, 删除行数, 未改动行数, 改动块列表）。"""
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    added = removed = unchanged = 0
    blocks = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            unchanged += i2 - i1
            continue
        added += j2 - j1
        removed += i2 - i1
        blocks.append((tag, i1 + 1, i2, j1 + 1, j2))
    return added, removed, unchanged, blocks


def span1(start: int, end: int) -> str:
    """1 基、闭区间行号：span1(3, 4) -> 第 3-4 行。"""
    return f"第 {start} 行" if end <= start else f"第 {start}-{end} 行"


def print_diff(old_text: str, new_text: str, src_label: str, dst_label: str,
               context: int, use_color: bool,
               sink: list[str] | None = None) -> tuple[int, int, int, list[tuple]]:
    """打印 git 风格差异。sink 不为空时把同样的内容收集起来，方便写 UTF-8 报告。"""

    def out(text: str = "") -> None:
        print(text)
        if sink is not None:
            sink.append(text)

    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    added, removed, unchanged, blocks = diff_stats(old_lines, new_lines)

    out(f"源文件：{src_label}  （{len(old_lines)} 行）")
    out(f"草稿  ：{dst_label}  （{len(new_lines)} 行）")
    out(f"统计  ：+{added} 行  -{removed} 行  未改动 {unchanged} 行  {len(blocks)} 处改动块")

    if blocks:
        out("\n改动位置：")
        for tag, i1, i2, j1, j2 in blocks:
            kind = {"replace": "改写", "delete": "删除", "insert": "新增"}.get(tag, tag)
            if tag == "insert":
                old_span = f"第 {i1 - 1} 行之后"
                new_span = span1(j1, j2)
            elif tag == "delete":
                old_span = span1(i1, i2)
                new_span = f"第 {j1 - 1} 行之后"
            else:
                old_span = span1(i1, i2)
                new_span = span1(j1, j2)
            out(f"  [{kind}] 原文件{old_span} → 草稿{new_span}")

    out(f"\n--- a/{src_label}")
    out(f"+++ b/{dst_label}")
    for line in difflib.unified_diff(old_lines, new_lines, lineterm="", n=context):
        if line.startswith(("---", "+++")):
            continue
        out(paint(line, use_color))
    return added, removed, unchanged, blocks


def write_report(lines: list[str], target: str) -> None:
    path = resolve_path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n报告已写入：{rel(path)}")


# ---------------------------------------------------------------- 子命令

def cmd_new(args) -> int:
    src = resolve_path(args.source)
    if not src.is_file():
        raise SystemExit(f"源文件不存在：{src}")
    DRAFTS.mkdir(parents=True, exist_ok=True)
    draft = DRAFTS / f"{src.stem}-{file_stamp()}.draft{src.suffix}"
    if draft.exists():
        raise SystemExit(f"草稿已存在：{rel(draft)}（换一分钟再试）")

    shutil.copy2(src, draft)
    meta = load_meta()
    meta[draft.name] = {
        "source": rel(src),
        "source_sha256": sha256_of_bytes(src.read_bytes()),
        "created": datetime.now().isoformat(timespec="seconds"),
        "applied": False,
    }
    save_meta(meta)

    print(f"已生成草稿：{rel(draft)}")
    print(f"源文件：{rel(src)}（未改动）")
    print("\n改完草稿后看差异：")
    print(f"  python DSHCode/scripts/draft.py diff {rel(src)} {rel(draft)}")
    return 0


def cmd_diff(args) -> int:
    src = resolve_path(args.source)
    draft = resolve_path(args.draft)
    for path, name in ((src, "源文件"), (draft, "草稿")):
        if not path.is_file():
            raise SystemExit(f"{name}不存在：{path}")

    old_text, new_text = read_text(src), read_text(draft)
    if old_text == new_text:
        print(f"草稿与源文件内容完全相同，没有差异：{rel(src)}")
        return 0

    use_color = sys.stdout.isatty() and not args.no_color
    sink: list[str] | None = [] if getattr(args, "report", None) else None
    print_diff(old_text, new_text, rel(src), rel(draft), args.context, use_color, sink)
    if sink is not None:
        write_report(sink, args.report)
    return 0


def cmd_apply(args) -> int:
    src = resolve_path(args.source)
    draft = resolve_path(args.draft)
    for path, name in ((src, "源文件"), (draft, "草稿")):
        if not path.is_file():
            raise SystemExit(f"{name}不存在：{path}")

    src_bytes, draft_bytes = src.read_bytes(), draft.read_bytes()
    if src_bytes == draft_bytes:
        print("草稿与源文件内容完全相同，无需写入。")
        return 0

    meta = load_meta()
    info = meta.get(draft.name)
    if info and not args.force:
        if info.get("source") and info["source"] != rel(src):
            raise SystemExit(
                f"这份草稿是为 {info['source']} 起草的，与当前源文件 {rel(src)} 不配对。\n"
                "确认要写进去请加 --force"
            )
        if info.get("source_sha256") and info["source_sha256"] != sha256_of_bytes(src_bytes):
            raise SystemExit(
                "源文件在起草之后被改过了（内容指纹对不上）。\n"
                "为避免覆盖你的手动修改，请重新出草稿；确实要强行写入请加 --force"
            )

    use_color = sys.stdout.isatty() and not args.no_color
    print("即将写入的差异：\n")
    print_diff(
        src_bytes.decode("utf-8-sig", errors="replace"),
        draft_bytes.decode("utf-8-sig", errors="replace"),
        rel(src), rel(draft), args.context, use_color,
    )

    if not args.yes:
        answer = input("\n确认把草稿写入源文件？[y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("已取消，源文件未改动。")
            return 0

    BACKUPS.mkdir(parents=True, exist_ok=True)
    backup_dir = BACKUPS / file_stamp()
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / src.name
    shutil.copy2(src, backup)

    src.write_bytes(draft_bytes)

    if info is not None:
        info["applied"] = True
        info["applied_at"] = datetime.now().isoformat(timespec="seconds")
        save_meta(meta)

    print(f"\n已写入：{rel(src)}")
    print(f"写入前的副本：{rel(backup)}")
    print("不满意可以再用这份副本还原。")
    return 0


def cmd_list(_args) -> int:
    if not DRAFTS.is_dir():
        print("还没有草稿。")
        return 0
    meta = load_meta()
    drafts = sorted(p for p in DRAFTS.glob("*.draft.*") if p.is_file())
    if not drafts:
        print("还没有草稿。")
        return 0
    print(f"共 {len(drafts)} 份草稿：\n")
    for draft in drafts:
        info = meta.get(draft.name, {})
        status = "已写入" if info.get("applied") else "待确认"
        print(f"  [{status}] {rel(draft)}")
        print(f"           源文件：{info.get('source', '（未知）')}    起草：{info.get('created', '（未知）')}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="学习笔记草稿工作流：源文件不动，先出草稿")
    sub = parser.add_subparsers(dest="command", required=True)

    p_new = sub.add_parser("new", help="按源文件复制出一份草稿")
    p_new.add_argument("source")
    p_new.set_defaults(func=cmd_new)

    p_diff = sub.add_parser("diff", help="以 git 风格显示源文件和草稿的差异")
    p_diff.add_argument("source")
    p_diff.add_argument("draft")
    p_diff.add_argument("-U", "--context", type=int, default=3, help="上下文行数，默认 3")
    p_diff.add_argument("--no-color", action="store_true", help="不使用彩色输出")
    p_diff.add_argument("--report", help="把差异另存为 UTF-8 文件(控制台吞中文时用这个)")
    p_diff.set_defaults(func=cmd_diff)

    p_apply = sub.add_parser("apply", help="确认后把草稿写回源文件")
    p_apply.add_argument("source")
    p_apply.add_argument("draft")
    p_apply.add_argument("-y", "--yes", action="store_true", help="跳过 y/N 确认")
    p_apply.add_argument("--force", action="store_true", help="忽略指纹校验，强制写入")
    p_apply.add_argument("-U", "--context", type=int, default=3)
    p_apply.add_argument("--no-color", action="store_true")
    p_apply.set_defaults(func=cmd_apply)

    p_list = sub.add_parser("list", help="列出所有草稿")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
