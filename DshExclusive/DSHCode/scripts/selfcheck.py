#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""推送前自查: 检查"属于 AI 的文件"有没有忘记更新.

用户 2026-11-15 定的规矩: **每次说"推送"之前先自查一遍, 该更新的更新完再推**.

自查内容:
  1. scripts/ 下的每个脚本, 是否在 README / 02 文件清单 / 08 迁移说明里登记过
  2. DSHMemory 下的每个文件, 是否出现在 README 的阅读顺序里
  3. 记忆和说明文档里, 有没有过时的说法(如"6 个脚本""还不是 git 仓库")
  4. 有没有一次性临时文件没清理(reports/_*.txt、__pycache__、*.pyc)
  5. .gitignore 是否仍忽略 Bak/, 且 Bak 确实不在版本控制里

只读, 不改任何文件. 有问题时退出码为 1.

用法:
    python DshExclusive/DSHCode/scripts/selfcheck.py
    python DshExclusive/DSHCode/scripts/selfcheck.py --report 报告.txt
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

# 这些说法一旦出现在文档里, 基本就是没跟上变化
STALE_PATTERNS = [
    "6 个脚本", "5 个脚本", "6 个 Python 脚本",
    "还不是 git 仓库", "没有 `.git`", "不含 Bak/ 和 DSHCode",
    "8 个主题文件", "--include-backups",
]


def find_root() -> Path:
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
    raise SystemExit("找不到工作区根目录")


ROOT = find_root()
DSHCODE = Path(__file__).resolve().parents[1]
DSHMEM = DSHCODE.parent / "DSHMemory"

# 需要互相登记的文档
DOC_README = DSHCODE / "README.md"
DOC_LIST = DSHMEM / "02-工作区与文件清单.md"
DOC_MIGRATE = DSHMEM / "08-迁移说明.md"
DOC_RULES = DSHMEM / "01-协作规则.md"
# 查过时说法时扫的范围
SCAN_FILES = [
    DOC_README, DOC_LIST, DOC_MIGRATE, DOC_RULES,
    DSHMEM / "README.md", DSHMEM / "04-当前进度与待办.md",
    DSHMEM / "05-环境与已知问题.md", DSHMEM / "07-对话上下文.md",
    ROOT / "00-项目说明.md",
]


def read(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="推送前自查(只读)")
    parser.add_argument("--report", help="把结果另存为 UTF-8 文件")
    args = parser.parse_args(argv)

    # 中文 Windows 控制台可能是 GBK, 打不出 ✓ 会直接抛异常, 这里退化成 ? 而不是崩
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

    lines: list[str] = []
    problems = 0

    def emit(text: str = "") -> None:
        lines.append(text)
        print(text)

    def fail(text: str) -> None:
        nonlocal problems
        problems += 1
        emit("  ✗ " + text)

    emit(f"工作区: {ROOT}")
    emit(f"工具目录: {DSHCODE.relative_to(ROOT).as_posix()}")
    emit()

    # ---- 1. 脚本是否登记 ----
    scripts = sorted(p for p in (DSHCODE / "scripts").glob("*.py") if not p.name.startswith("_"))
    emit(f"一、脚本登记检查({len(scripts)} 个脚本)")
    docs = {"DSHCode/README.md": read(DOC_README),
            "02-工作区与文件清单": read(DOC_LIST),
            "08-迁移说明": read(DOC_MIGRATE)}
    for script in scripts:
        missing = [name for name, text in docs.items() if script.name not in text]
        if missing:
            fail(f"{script.name} 没有登记在: {'、'.join(missing)}")
        else:
            emit(f"  ✓ {script.name}")
    emit()

    # ---- 2. 记忆文件是否都在阅读顺序里 ----
    mem_files = sorted(p.name for p in DSHMEM.glob("*.md") if p.name != "README.md")
    readme = read(DSHMEM / "README.md")
    emit(f"二、记忆文件阅读顺序检查({len(mem_files)} 个文件)")
    for name in mem_files:
        if name in readme:
            emit(f"  ✓ {name}")
        else:
            fail(f"{name} 不在 DSHMemory/README.md 的阅读顺序里")
    emit()

    # ---- 3. 过时说法 ----
    emit("三、过时说法检查")
    hits = 0
    for path in SCAN_FILES:
        text = read(path)
        for pattern in STALE_PATTERNS:
            if pattern in text:
                hits += 1
                fail(f"{path.relative_to(ROOT).as_posix()} 里还有: 「{pattern}」")
    if not hits:
        emit("  ✓ 没有发现过时说法")
    emit()

    # ---- 4. 临时文件 ----
    emit("四、临时文件检查")
    junk = []
    for path in (DSHCODE / "reports").glob("_*.txt"):
        junk.append(path)
    for path in ROOT.rglob("__pycache__"):
        if "Bak" not in path.parts:
            junk.append(path)
    for path in ROOT.rglob("*.pyc"):
        # __pycache__ 目录已经报过了, 里面的 .pyc 不重复计数
        if "Bak" not in path.parts and path.parent.name != "__pycache__":
            junk.append(path)
    if junk:
        for path in junk:
            fail(f"多余的临时文件/目录: {path.relative_to(ROOT).as_posix()}")
    else:
        emit("  ✓ 没有残留的临时文件")
    emit()

    # ---- 5. Bak 的 git 状态 ----
    emit("五、Bak 与 git 检查")
    gitignore = read(ROOT / ".gitignore")
    if "Bak/" in gitignore:
        emit("  ✓ .gitignore 已忽略 Bak/")
    else:
        fail(".gitignore 里没有忽略 Bak/")

    proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", "ls-files", "--", "Bak"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        emit("  · 跳过(这里不是 git 仓库或 git 不可用)")
    else:
        tracked = [line for line in proc.stdout.splitlines() if line.strip()]
        if tracked:
            fail(f"还有 {len(tracked)} 个 Bak 下的文件被 git 跟踪(应全部移出)")
        else:
            emit("  ✓ Bak/ 已完全不在版本控制里")
    emit()

    # ---- 汇总 ----
    emit("=" * 60)
    if problems:
        emit(f"自查结果: 发现 {problems} 个问题, 先修完再推送")
    else:
        emit("自查结果: 全部通过, 可以推送")

    if args.report:
        report = Path(args.report)
        if not report.is_absolute():
            report = ROOT / report
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n报告: {report.relative_to(ROOT).as_posix()}")

    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
