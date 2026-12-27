#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""笔记备份工具。

把整个工作区(除了 `Bak/`、`.git/`、`__pycache__/`、`DshExclusive/DSHCode/backups/`)复制到
    Bak/年.月.日;时.分/
例如 Bak/2026.11.8;11.30/，命名格式和你原来的备份保持一致，精确到分钟。

注意: `Bak/` 是**本地归档**, 不进 git(`.gitignore` 已忽略); 新机器上没有 Bak/ 时本脚本会自动创建。

用法：
    python DshCode/scripts/backup.py                 # 正式备份
    python DSHCode/scripts/backup.py --dry-run       # 只预览
    python DSHCode/scripts/backup.py --stamp 2026.11.8;12.00
    python DSHCode/scripts/backup.py --force         # 目标文件夹已存在时覆盖

每个备份文件夹里会多一个 `_备份清单.txt`，记录每个文件的 SHA-256 和大小，
以后想确认“这份备份有没有坏掉”可以直接比对。
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from datetime import datetime
from pathlib import Path

# 不参与备份的目录名（任意层级）：备份本身、Git 元数据、Python 缓存
EXCLUDE_PARTS = {"Bak", ".git", "__pycache__"}
# 兼容旧版本里用过的变量名
EXCLUDE_TOP = EXCLUDE_PARTS


def find_root() -> Path:
    """定位工作区根目录。

    2026-11-08 之后目录结构变成：
        <工作区>/Bak/、<工作区>/DshExclusive/DSHCode|DSHMemory|DSHUserMemory
    所以不能再靠"同时含 Bak 和 DSHCode"判断，改成三级兜底：
      1. 往上找到含 Bak/ 的目录（笔记仓库根）
      2. 往上找到含 DshExclusive/ 的目录
      3. 往上找到含 00-项目说明.md 或 Git.md 的目录
    """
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


def make_stamp(now: datetime | None = None) -> str:
    """2026.11.8;11.30 —— 和你原来的备份命名一致，精确到分钟。"""
    now = now or datetime.now()
    return f"{now.year}.{now.month}.{now.day};{now.hour:02d}.{now.minute:02d}"


def sha256_of(path: Path, buf_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(buf_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def collect_files(root: Path) -> list[Path]:
    files = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        # 任意层级命中排除名就跳过（支持 DshExclusive/ 这种嵌套结构）
        if any(part in EXCLUDE_PARTS for part in rel.parts):
            continue
        # 草稿写回前的临时副本, 备份它们等于备份套备份
        if rel.as_posix().startswith("DshExclusive/DSHCode/backups/"):
            continue
        files.append(path)
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def write_manifest(dest: Path, files_by_rel: list[tuple[str, Path]], stamp: str) -> Path:
    total = sum(p.stat().st_size for _, p in files_by_rel)
    lines = [
        f"备份时间: {stamp}",
        f"文件数量: {len(files_by_rel)}",
        f"总字节数: {total}",
        "",
        "SHA-256                                                           大小        相对路径",
    ]
    for rel, path in files_by_rel:
        lines.append(f"{sha256_of(path)}  {path.stat().st_size:>9}  {rel}")
    out = dest / "_备份清单.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def verify_backup(root: Path, dest: Path) -> int:
    """把一份已有备份和当前源文件逐个比对，确认没坏、也没漏。"""
    if not dest.is_dir():
        raise SystemExit(f"备份文件夹不存在：{dest}")

    files = collect_files(root)
    missing: list[str] = []
    different: list[str] = []
    checked = 0

    for src in files:
        rel_path = src.relative_to(root)
        target = dest / rel_path
        if not target.is_file():
            missing.append(rel_path.as_posix())
            continue
        checked += 1
        if sha256_of(src) != sha256_of(target):
            different.append(rel_path.as_posix())

    backed_up = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
    backed_up.discard("_备份清单.txt")
    extra = sorted(backed_up - {src.relative_to(root).as_posix() for src in files})

    print(f"备份文件夹：{dest.relative_to(root)}")
    print(f"比对文件：{checked} 个")
    if missing:
        print(f"缺失（源文件有、备份里没有）：{len(missing)}")
        for item in missing:
            print(f"  - {item}")
    if different:
        print(f"内容不一致：{len(different)}")
        for item in different:
            print(f"  ! {item}")
    if extra:
        print(f"备份里多出来的文件（源文件已删除或改名）：{len(extra)}")
        for item in extra:
            print(f"  + {item}")
    if not (missing or different):
        print("结果：备份完整，内容和源文件一致")
        return 0
    print("结果：备份和当前源文件不一致（如果你之后改过笔记，这是正常的）")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="把学习笔记备份到 Bak/年.月.日;时.分/")
    parser.add_argument("--root", help="工作区根目录，默认自动识别")
    parser.add_argument("--stamp", help="自定义时间戳，例如 2026.11.8;12.00")
    parser.add_argument("--dry-run", action="store_true", help="只预览，不复制")
    parser.add_argument("--force", action="store_true", help="目标文件夹已存在时覆盖")
    parser.add_argument("--verify", metavar="备份文件夹",
                        help="不新建备份，只把这个已有备份和当前源文件比对一遍")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve() if args.root else ROOT
    bak_dir = root / "Bak"
    if not bak_dir.is_dir():
        # 备份是本地归档, 不进 git; 换到新机器上可能根本没有 Bak/, 自动建一个就行
        print(f"提示: {root} 下没有 Bak/, 自动创建(备份不进 git, 没有它是正常的)")
        bak_dir.mkdir(parents=True, exist_ok=True)

    if args.verify:
        target = Path(args.verify)
        if not target.is_absolute():
            target = root / target
        return verify_backup(root, target)

    stamp = args.stamp or make_stamp()
    dest = root / "Bak" / stamp

    files = collect_files(root)
    if not files:
        raise SystemExit("没有找到需要备份的文件")

    # dry-run 不落盘，所以目标已存在也不该报错（只要不覆盖就行）
    if dest.exists() and not args.force and not args.dry_run:
        raise SystemExit(f"备份文件夹已存在：{dest.relative_to(root)}\n换一分钟再跑，或加 --force 覆盖")
    if dest.exists() and args.force and not args.dry_run:
        shutil.rmtree(dest)

    print(f"工作区：{root}")
    print(f"备份到：{dest.relative_to(root)}")
    print(f"文件数：{len(files)}")

    if args.dry_run:
        for path in files:
            print(f"  预览  {path.relative_to(root).as_posix()}  ({path.stat().st_size} 字节)")
        print("\n--dry-run：没有写入任何文件")
        return 0

    copied: list[tuple[str, Path]] = []
    for src in files:
        rel_path = src.relative_to(root)
        target = dest / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        copied.append((rel_path.as_posix(), target))

    # 复制后再校验一遍，确保备份和源文件一字不差
    bad = []
    for rel_path, target in copied:
        source = root / rel_path
        if sha256_of(source) != sha256_of(target):
            bad.append(rel_path)

    manifest = write_manifest(dest, copied, stamp)
    print(f"已备份 {len(copied)} 个文件 → {dest.relative_to(root)}")
    print(f"清单：{manifest.relative_to(root)}")
    if bad:
        print("以下文件校验不一致，请重跑备份：", file=sys.stderr)
        for item in bad:
            print(f"  {item}", file=sys.stderr)
        return 1
    print("校验通过：备份内容与源文件一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
