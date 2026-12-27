#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把当前笔记和某一份 Bak 备份对比, 看用户到底改了哪些文件(只读).

为什么按"文件名"对比: 用户会整理目录(把 Git.md 挪进 Git/, 图片挪进 media/),
按路径比会全显示"缺失 + 新增", 看不出真正改了什么.

用法:
    python DshExclusive/DSHCode/scripts/compare_backup.py
    python DshExclusive/DSHCode/scripts/compare_backup.py "Bak/2026.11.8;11.14"
    python DshExclusive/DSHCode/scripts/compare_backup.py --report DshExclusive/DSHCode/reports/对比.txt
"""

from __future__ import annotations

import argparse
import hashlib
import difflib
from pathlib import Path

EXCLUDE_PARTS = {"Bak", ".git", "DshExclusive", "__pycache__"}
SUFFIXES = {".md", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def find_root() -> Path:
    here = Path(__file__).resolve()
    for cand in here.parents:
        if (cand / "Bak").is_dir():
            return cand
    raise SystemExit("找不到工作区根目录(没有 Bak/)")


ROOT = find_root()


def sha256_of(path: Path, buf: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(buf)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def collect(base: Path, suffixes: set[str]) -> dict[str, Path]:
    """按文件名索引, 同名冲突时保留第一个并记下冲突数。"""
    found: dict[str, Path] = {}
    for path in base.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in suffixes:
            continue
        rel = path.relative_to(base)
        if any(part in EXCLUDE_PARTS for part in rel.parts):
            continue
        found.setdefault(path.name, path)
    return found


def count_lines(path: Path) -> int:
    try:
        return len(path.read_bytes().decode("utf-8-sig", errors="replace").splitlines())
    except OSError:
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="当前笔记 vs 备份, 按文件名对比")
    parser.add_argument("backup", nargs="?", help="备份目录, 默认取 Bak/ 下最新的一份")
    parser.add_argument("--report", help="把结果另存为 UTF-8 文件")
    args = parser.parse_args()

    if args.backup:
        backup_dir = Path(args.backup)
        if not backup_dir.is_absolute():
            backup_dir = ROOT / backup_dir
    else:
        candidates = sorted(
            (p for p in (ROOT / "Bak").iterdir() if p.is_dir()),
            key=lambda p: p.name,
        )
        if not candidates:
            raise SystemExit("Bak/ 下没有备份")
        backup_dir = candidates[-1]

    current = collect(ROOT, SUFFIXES)
    old = collect(backup_dir, SUFFIXES)

    lines: list[str] = []

    def emit(text: str = "") -> None:
        lines.append(text)
        print(text)

    emit(f"当前工作区：{ROOT}")
    emit(f"对比备份  ：{backup_dir.relative_to(ROOT).as_posix()}")
    emit(f"当前文件 {len(current)} 个，备份里 {len(old)} 个")
    emit("")

    same, changed, added = [], [], []
    for name, path in sorted(current.items()):
        if name not in old:
            added.append((name, path))
        elif sha256_of(path) == sha256_of(old[name]):
            same.append(name)
        else:
            changed.append((name, path, old[name]))

    removed = sorted(set(old) - set(current))

    emit(f"一、内容完全没变：{len(same)} 个")
    if same:
        emit("   " + "、".join(same))
    emit("")

    emit(f"二、内容变了：{len(changed)} 个")
    for name, path, old_path in changed:
        old_lines, new_lines = count_lines(old_path), count_lines(path)
        emit(f"   {name}  {old_lines} 行 → {new_lines} 行")
        if path.suffix.lower() == ".md":
            diff = list(difflib.unified_diff(
                old_path.read_bytes().decode("utf-8-sig", errors="replace").splitlines(),
                path.read_bytes().decode("utf-8-sig", errors="replace").splitlines(),
                lineterm="", n=0,
            ))
            plus = sum(1 for d in diff if d.startswith("+") and not d.startswith("+++"))
            minus = sum(1 for d in diff if d.startswith("-") and not d.startswith("---"))
            emit(f"      +{plus} / -{minus} 行")
    emit("")

    emit(f"三、新增（备份里没有）：{len(added)} 个")
    for name, path in added:
        emit(f"   {name}  ({path.relative_to(ROOT).as_posix()})")
    emit("")

    emit(f"四、备份里有、现在没有：{len(removed)} 个")
    for name in removed:
        emit(f"   {name}")
    emit("")

    emit("五、当前目录分布")
    buckets: dict[str, int] = {}
    for name, path in current.items():
        rel = path.relative_to(ROOT)
        key = rel.parts[0] if len(rel.parts) > 1 else "(根目录)"
        buckets[key] = buckets.get(key, 0) + 1
    for key, value in sorted(buckets.items()):
        emit(f"   {key}: {value} 个")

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
