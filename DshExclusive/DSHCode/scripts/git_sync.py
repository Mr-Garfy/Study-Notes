#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键提交并推送: git add -A → commit(自动写说明) → push.

为什么是 Python 而不是 shell: 这台机器上 PowerShell 在 DSH 受限沙箱里起不来,
但 Python 能直接调 git, 换到 Linux 也能用.

用法:
    python DshExclusive/DSHCode/scripts/git_sync.py
        预演(默认): 只列出会提交哪些文件、用什么说明, 什么都不改

    python DshExclusive/DSHCode/scripts/git_sync.py --yes
        真的提交 + 推送, 说明自动生成

    python DshExclusive/DSHCode/scripts/git_sync.py --yes -m "更新 Linux.md 的 desktop 参数说明"
        自己写说明(推荐: 说明写清楚, git log 才好看)

    python DshExclusive/DSHCode/scripts/git_sync.py --yes --no-push
        只提交到本地, 不推远程

    python DshExclusive/DSHCode/scripts/git_sync.py --yes --with-bak
        连 Bak/ 备份一起提交(默认跳过: 备份是本地归档, 不进远程)

    python DshExclusive/DSHCode/scripts/git_sync.py --yes --all
        什么都不跳过(含 Bak/ 和草稿回滚副本)

设计要点:
  * **默认 dry-run**, 不加 --yes 不会动仓库
  * **默认不提交 `Bak/`** —— 备份是整份工作区的副本, 进 git 会让仓库暴涨
  * 说明按用户习惯生成: 中文 + "增加/更新/补充 + 内容", 还能自动附上文件清单
  * 没有改动就直接说"没东西可提交", 不会产生空提交
  * 推送前检查有没有上游分支; 没有就提示怎么设, 不瞎推
  * 只依赖 Python 标准库 + 系统里的 git
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

# 默认不提交的路径(相对仓库根):
#   Bak/ 是本地备份归档, 每份都是整工作区副本, 进 git 会暴涨
#   DshExclusive/DSHCode/backups/ 是草稿写回前的临时副本
SKIP_PREFIXES = ("Bak/", "DshExclusive/DSHCode/backups/")
# 任何层级出现这些名字都跳过
SKIP_PARTS = {"__pycache__"}
SKIP_SUFFIXES = {".pyc", ".pyo"}
# 生成说明时, 最多在标题里列几个文件名
MAX_NAMES_IN_SUBJECT = 3
# 说明里优先展示的目录(笔记最要紧)
PRIORITY_PREFIXES = ("Study-Notes/", "00-项目说明.md", "DshExclusive/DSHMemory/",
                     "DshExclusive/DSHUserMemory/", "DshExclusive/DSHCode/scripts/")


def find_root() -> Path:
    """定位仓库根目录(三级兜底, 和别的脚本一致)."""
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


class _Tee:
    """把输出同时留一份, 好在控制台吞中文时写进 UTF-8 文件."""

    def __init__(self, stream):
        self.stream = stream
        self.chunks: list[str] = []

    def write(self, text: str) -> int:
        self.chunks.append(text)
        return self.stream.write(text)

    def flush(self) -> None:
        self.stream.flush()

    def reconfigure(self, **kwargs):          # 兼容别处可能调用
        return getattr(self.stream, "reconfigure", lambda **_: None)(**kwargs)


def git(*args: str, check: bool = False) -> subprocess.CompletedProcess:
    """跑一条 git 命令. 关掉 quotepath, 免得中文文件名被转成 \\346\\226\\207 这种."""
    cmd = ["git", "-c", "core.quotepath=false", *args]
    try:
        proc = subprocess.run(
            cmd, cwd=ROOT, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
    except FileNotFoundError:
        raise SystemExit("找不到 git 命令: 先确认 git 已安装并在 PATH 里")
    if check and proc.returncode != 0:
        detail = (proc.stdout + proc.stderr).strip()
        raise SystemExit(f"命令失败: git {' '.join(args)}\n{detail}")
    return proc


# ---------------------------------------------------------------- 读取状态

def repo_ok() -> bool:
    return git("rev-parse", "--git-dir").returncode == 0


def current_branch() -> str:
    proc = git("rev-parse", "--abbrev-ref", "HEAD")
    return proc.stdout.strip() or "(未知)"


def has_upstream() -> bool:
    return git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").returncode == 0


def gitlink_paths() -> set[str]:
    """返回被 git 当成"嵌套仓库"(gitlink) 的路径, 例如 Bak/2026.11.8;11.04."""
    proc = git("ls-files", "-s")
    paths = set()
    for line in proc.stdout.splitlines():
        if line.startswith("160000 "):
            paths.add(line.split("\t", 1)[-1])
    return paths


def status_entries() -> list[tuple[str, str]]:
    """返回 [(状态码, 相对路径)], 状态码如 ?? A M D R."""
    proc = git("status", "--porcelain", check=True)
    entries: list[tuple[str, str]] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        code = line[:2].strip()
        path = line[3:].strip()
        if " -> " in path:                       # 重命名: "old -> new"
            path = path.split(" -> ", 1)[1]
        path = path.strip('"')
        if is_skipped(path):
            continue
        entries.append((code, path))
    return entries


def is_skipped(path: str) -> bool:
    if any(path.startswith(prefix) for prefix in SKIP_PREFIXES):
        return True
    parts = Path(path).parts
    if any(part in SKIP_PARTS for part in parts):
        return True
    return Path(path).suffix in SKIP_SUFFIXES


def priority(path: str) -> int:
    """排序用: 笔记排最前面, 备份排最后."""
    for index, prefix in enumerate(PRIORITY_PREFIXES):
        if path.startswith(prefix):
            return index
    return len(PRIORITY_PREFIXES) + (1 if path.startswith("Bak/") else 0)


def classify(entries: list[tuple[str, str]]) -> tuple[list[str], list[str], list[str]]:
    """拆成 (新增, 修改, 删除)."""
    added, modified, deleted = [], [], []
    for code, path in entries:
        if code == "??" or code.startswith("A"):
            added.append(path)
        elif code.startswith("D"):
            deleted.append(path)
        else:
            modified.append(path)
    return added, modified, deleted


# ---------------------------------------------------------------- 生成说明

def short_name(path: str) -> str:
    """取最后两段, 既看得懂又不太长."""
    parts = Path(path).parts
    return "/".join(parts[-2:]) if len(parts) >= 2 else path


def auto_message(entries: list[tuple[str, str]]) -> tuple[str, str]:
    """按用户习惯生成 (标题, 正文).

    用户提交信息的风格: 中文, "增加…/更新…/补充…", 逗号分隔.
    """
    added, modified, deleted = classify(entries)
    total = len(entries)

    if not deleted and not modified:
        verb = "增加"
        names = added
    elif not added and not modified:
        verb = "删除"
        names = deleted
    else:
        verb = "更新"
        names = [p for _, p in entries]

    shown = [short_name(p) for p in names[:MAX_NAMES_IN_SUBJECT]]
    if total <= MAX_NAMES_IN_SUBJECT:
        subject = f"{verb} { '、'.join(shown) }"
    else:
        subject = f"{verb} { '、'.join(shown) } 等 {total} 个文件"

    body_lines = ["涉及文件:"]
    for code, path in entries:
        body_lines.append(f"- [{code}] {path}")
    body = "\n".join(body_lines)
    return subject, body


# ---------------------------------------------------------------- 主流程

def main(argv: list[str] | None = None) -> int:
    global SKIP_PREFIXES
    parser = argparse.ArgumentParser(description="一键 git add + commit + push(默认只预演)")
    parser.add_argument("-y", "--yes", action="store_true", help="真的执行(不加就只预演)")
    parser.add_argument("-m", "--message", help="提交说明标题(不填就自动生成)")
    parser.add_argument("--no-push", action="store_true", help="只提交, 不推送")
    parser.add_argument("--with-bak", action="store_true",
                        help="连 Bak/ 备份一起提交(默认跳过)")
    parser.add_argument("--with-rollback", action="store_true",
                        help="连 DshExclusive/DSHCode/backups/ 一起提交(默认跳过)")
    parser.add_argument("--all", action="store_true", help="什么都不跳过")
    parser.add_argument("--skip", action="append", default=[], metavar="路径前缀",
                        help="额外跳过某些路径(可以写多次), 例如 --skip reports/")
    args = parser.parse_args(argv)

    skip = list(SKIP_PREFIXES)
    if args.all:
        skip = []
    else:
        if args.with_bak:
            skip = [p for p in skip if not p.startswith("Bak")]
        if args.with_rollback:
            skip = [p for p in skip if "backups" not in p]
    SKIP_PREFIXES = tuple(skip) + tuple(args.skip)

    if not repo_ok():
        raise SystemExit(f"{ROOT} 不是 git 仓库(找不到 .git)")

    entries = status_entries()
    entries.sort(key=lambda item: (priority(item[1]), item[1]))
    links = gitlink_paths()
    branch = current_branch()

    print(f"仓库: {ROOT}")
    print(f"分支: {branch}")
    print()

    if not entries:
        print("没有需要提交的改动, 什么都没做.")
        return 0

    added, modified, deleted = classify(entries)
    print(f"将要提交 {len(entries)} 个文件:  新增 {len(added)} / 修改 {len(modified)} / 删除 {len(deleted)}")
    for code, path in entries:
        note = "   ← 嵌套仓库(gitlink), 每次都会显示为已修改" if path in links else ""
        print(f"  [{code}] {path}{note}")
    print()

    subject, body = auto_message(entries)
    if args.message:
        subject = args.message
        body = ""
    print(f"提交说明: {subject}")
    if body:
        print("   " + body.replace("\n", "\n   "))
    print()

    if not args.yes:
        print("这是预演: 什么都没改. 确认后加 --yes 才会真的提交.")
        print(f"  python {Path(__file__).relative_to(ROOT).as_posix()} --yes"
              + (f' -m "{subject}"' if args.message else ""))
        return 0

    # 1) add —— 交给 .gitignore 过滤
    # 注意: 不要在这里显式写 ":(exclude)Bak" 这类路径, 显式提到被忽略的路径 git 会直接报错.
    add_args = ["add", "-A", "--", "."]
    print("$ git " + " ".join(add_args))
    added = git(*add_args)
    if added.returncode != 0:
        detail = (added.stdout + added.stderr).strip()
        raise SystemExit(f"git add 失败:\n{detail}")

    # 少数情况下要强行把被忽略的目录也加进来(用户显式要求时)
    force_targets = []
    if args.all or args.with_bak:
        force_targets.append("Bak")
    if args.all or args.with_rollback:
        force_targets.append("DshExclusive/DSHCode/backups")
    for target in force_targets:
        if (ROOT / target).exists():
            git("add", "-f", "--", target)

    staged = git("diff", "--cached", "--quiet")
    if staged.returncode == 0:
        print("暂存区是空的(改动可能被排除规则全部过滤了), 没有提交.")
        return 0

    # 2) commit
    commit_args = ["commit", "-m", subject]
    if body:
        commit_args += ["-m", body]
    print(f"$ git commit -m \"{subject}\"")
    result = git(*commit_args)
    print((result.stdout + result.stderr).strip())

    # 3) push
    if args.no_push:
        print("\n已提交到本地仓库, 按 --no-push 要求没有推送.")
    elif not has_upstream():
        print(f"\n已提交, 但分支 {branch} 没有上游, 没有推送.")
        print(f"先执行一次: git push -u origin {branch}")
    else:
        print("\n$ git push")
        pushed = git("push")
        output = (pushed.stdout + pushed.stderr).strip()
        if output:
            print(output)
        if pushed.returncode != 0:
            print("\n推送失败(网络/权限/冲突都可能). 提交已在本地, 可稍后手动 git push.")
            return 1

    last = git("log", "--oneline", "-1")
    print("\n最新提交: " + last.stdout.strip())
    return 0


if __name__ == "__main__":
    # --log FILE: 额外把输出写成 UTF-8 文件(这台机器控制台会吞中文, 用它才看得清)
    argv = sys.argv[1:]
    log_path = None
    if "--log" in argv:
        index = argv.index("--log")
        if index + 1 >= len(argv):
            raise SystemExit("--log 后面要跟文件路径")
        log_path = argv[index + 1]
        del argv[index:index + 2]

    tee = None
    if log_path:
        tee = _Tee(sys.stdout)
        sys.stdout = tee

    try:
        code = main(argv)
    finally:
        if tee is not None:
            target = Path(log_path)
            if not target.is_absolute():
                target = Path.cwd() / target
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("".join(tee.chunks), encoding="utf-8")

    raise SystemExit(code)
