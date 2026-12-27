#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""笔记体检工具。

只读，不会改动任何文件。检查项：

  错误  图片/链接指向的文件不存在、代码块没闭合、链接锚点找不到、明文口令
  警告  命令拼写错误（git commit-m、wc -i、ls -sfn …）、常见错别字、外链缺协议、标题跳级
  提示  代码块没标语言、行尾多余空格、连续空行过多、表格列数不齐

用法：
    python DSHCode/scripts/notes_check.py                 # 检查全部笔记
    python DSHCode/scripts/notes_check.py Git.md Linux    # 只检查指定文件/文件夹
    python DSHCode/scripts/notes_check.py --level warn    # 只看错误和警告
    python DSHCode/scripts/notes_check.py --no-color
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ERROR, WARN, INFO = "错误", "警告", "提示"
LEVEL_ORDER = {ERROR: 0, WARN: 1, INFO: 2}
EXCLUDE_PARTS = {"Bak", ".git", "DshExclusive", "DSHCode", "DSHMemory", "DSHUserMemory"}


def _pick(preferred: str, fallback: str) -> str:
    """终端不支持某个符号时退回 ASCII，避免中文 Windows 的 GBK 控制台直接报错。"""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        preferred.encode(encoding)
        return preferred
    except (UnicodeEncodeError, LookupError):
        return fallback


LEVEL_MARK = {ERROR: _pick("✗", "X"), WARN: _pick("⚠", "!"), INFO: _pick("·", "-")}
OK_MARK = _pick("✓", "OK")

# ---------------------------------------------------------------- 规则表

# 命令拼写类：(正则, 说明, 建议, 级别)
COMMAND_RULES = [
    (r"git\s+commit-[A-Za-z]", "git commit 和 -m 之间少了空格，命令会执行失败", "git commit -m \"说明\"", ERROR),
    (r"(?<![\w-])--\s+stat\b", "--stat 中间不能有空格", "--stat", ERROR),
    (r"(?<![\w-])\bwc\s+-i\b", "wc 没有 -i 选项，统计行数是 -l", "wc -l", ERROR),
    (r"\bls\s+-sfn\b", "创建链接用的是 ln，不是 ls", "ln -sfn 源 链接名", ERROR),
    (r"\bls\s+-sr\b", "创建链接用的是 ln，不是 ls", "ln -sr 源 链接名", WARN),
    (r"\bfafind\b", "fd-find 在 Ubuntu/Debian 下的命令名是 fdfind", "fdfind", WARN),
    (r"/usr/loacl/", "loacl 拼写错误", "/usr/local/", ERROR),
    (r"(?<![\w-])nafail\b", "挂载选项是 nofail（不是 nafail）", "nofail", ERROR),
    (r"(?<![\w-])uuser\b", "挂载选项是 user（不是 uuser）", "user", ERROR),
    (r"\barp-scana\b", "命令名是 arp-scan", "arp-scan", ERROR),
    (r"\bnginx?\s+-T\b", "疑似拼写问题", "nginx -T", INFO),
    (r"\bbings\s*\{", "niri 配置块是 binds", "binds { ... }", ERROR),
    (r"\bhomw\b", "home 拼写错误", "home", ERROR),
    (r"\bshfit\b", "shift 拼写错误", "shift", ERROR),
    (r"(?<![A-Za-z])carl\+", "ctrl 拼写错误", "ctrl", ERROR),
    (r"\bpagup\b|\bpagdown\b", "PageUp / PageDown 的写法", "pageup / pagedown", WARN),
    (r"\bbaiudu\b", "域名拼写错误：baiudu 应为 baidu", "baidu", ERROR),
    (r"\bn ｔｐｄａｔｅ|ｎｔｐｄａｔｅ", "命令用了全角字符，复制到终端会报错", "ntpdate -u alsdfes1", ERROR),
]

# 中文错别字/用词类：(正则, 说明, 建议, 级别)
TEXT_RULES = [
    (r"播放暂定", "“暂定”应为“暂停”", "播放暂停", ERROR),
    (r"关进次", "“关进次”应为“关键词”", "关键词", ERROR),
    (r"所有大小字母", "“大小字母”应为“大写字母”", "所有大写字母", ERROR),
    (r"无力内存", "“无力内存”应为“物理内存”", "物理内存", ERROR),
    (r"设计到", "“设计到”应为“涉及到”", "涉及到", WARN),
    (r"节电表", "“节电表”应为“节点表”", "节点表", WARN),
    (r"部颂", "规约里是“部颁”（97 部颁规约）", "部颁", WARN),
    (r"liunx|Liunx|niunx|Llnux", "Linux 拼写", "Linux", ERROR),
    (r"WARING", "GitHub 警告块写法是 WARNING", "[!WARNING]", WARN),
    (r"在i浮动", "多了一个 i", "在浮动", ERROR),
    (r"浮动于平铺", "“于”应为“与”", "浮动与平铺", ERROR),
    (r"关建词", "应为“关键词”", "关键词", ERROR),
    (r"mv重名", "应为“重命名”", "mv 重命名", ERROR),
    (r"控预制", "应为“遥控预置”", "遥控预置失败", WARN),
]

LINK_RE = re.compile(
    r"(?<!\\)(!?)\[([^\]]*)\]\(\s*<?([^)>\s]+)>?(?:\s+[\"'][^\"']*[\"'])?\s*\)"
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*([^\s`]*)")
HTML_ID_RE = re.compile(r"<a\s+[^>]*id=[\"']([^\"']+)[\"']", re.IGNORECASE)
CRED_RE = re.compile(
    r"(密码|口令|password|passwd)\s*[:：=]?\s*([A-Za-z0-9!@#$%^&*_.+\-]{3,24})",
    re.IGNORECASE,
)
# 单独一行的短口令，例如上一行写着“账号密码为”，下一行只有 R0ck9
SECRET_LINE_RE = re.compile(r"^[A-Za-z0-9!@#$%^&*_.+\-]{4,20}$")
PLACEHOLDER_TARGETS = {"地址", "链接", "链接地址", "图片地址", "url", "目标路径", "路径", "文件名", "图片", "图片描述"}
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
FULLWIDTH_RE = re.compile(r"[\uff01-\uff5e]")

KNOWN_LANGS = {
    "python", "py", "c", "cpp", "c++", "java", "js", "javascript", "ts", "typescript",
    "bash", "sh", "shell", "zsh", "console", "terminal", "linux", "powershell", "ps1",
    "batch", "bat", "cmd", "git", "md", "markdown", "yaml", "yml", "json", "ini",
    "conf", "config", "toml", "text", "txt", "plain", "plaintext", "sql", "html", "css",
    "xml", "mermaid", "rsync", "scp", "sftp", "zip", "tar", "gzip", "dockerfile",
    "vim", "nix", "kdl", "diff", "makefile", "cmake", "rust", "go", "php", "lua",
}


@dataclass
class Issue:
    line: int
    level: str
    code: str
    message: str


# ---------------------------------------------------------------- 工具函数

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
    """AI 工具区、记忆、备份、git 元数据、以及项目说明文档都不算"学习笔记"。"""
    if rel.name == "00-项目说明.md":
        return True
    return any(part in EXCLUDE_PARTS for part in rel.parts)


def slugify(title: str) -> str:
    text = title.strip().lower()
    text = re.sub(r"[`*_~\[\]()（）]", "", text)
    text = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", text)
    return re.sub(r"\s+", "-", text).strip("-")


def collect_notes(targets: list[str]) -> list[Path]:
    if not targets:
        files = [p for p in ROOT.rglob("*.md")
                 if p.is_file() and not is_excluded(p.relative_to(ROOT))]
        return sorted(files, key=lambda p: p.relative_to(ROOT).as_posix())

    found: list[Path] = []
    for target in targets:
        path = Path(target)
        if not path.is_absolute():
            path = ROOT / path
        if path.is_dir():
            found.extend(sorted(p for p in path.rglob("*.md") if p.is_file()))
        elif path.is_file():
            found.append(path)
        else:
            print(f"跳过不存在的路径：{target}", file=sys.stderr)
    # 去重并保持顺序
    seen, unique = set(), []
    for path in found:
        key = path.resolve()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


# ---------------------------------------------------------------- 单项检查

def check_links(path: Path, lines: list[str], in_code: list[bool],
                anchors: set[str], issues: list[Issue]) -> None:
    for idx, line in enumerate(lines, 1):
        if in_code[idx - 1]:
            continue
        for match in LINK_RE.finditer(line):
            is_image = match.group(1) == "!"
            target = match.group(3).strip()
            if not target:
                issues.append(Issue(idx, ERROR, "空链接", f"{'图片' if is_image else '链接'}目标为空"))
                continue
            if target.strip().lower() in PLACEHOLDER_TARGETS:
                continue  # 语法示例里的占位符，如 [显示名](地址 "提示")
            if target.startswith("#"):
                anchor = target[1:]
                if anchor and slugify(anchor) not in anchors and anchor not in anchors:
                    issues.append(Issue(idx, WARN, "锚点", f"找不到对应标题/id：{target}"))
                continue
            if re.match(r"^(https?:|mailto:|ftp:|data:)", target, re.IGNORECASE):
                continue
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", target):
                continue
            # 没有协议的域名，Markdown 会当成相对路径
            if re.match(r"^[\w.-]+\.(com|cn|net|org|io|dev|edu)(/|$)", target, re.IGNORECASE):
                issues.append(Issue(idx, WARN, "协议",
                                    f"外链缺少协议前缀，会被当成相对路径：{target} → https://{target}"))
                continue
            if FULLWIDTH_RE.search(target):
                issues.append(Issue(idx, ERROR, "全角",
                                    f"链接里有全角字符，可能复制自中文标点：{target}"))
                continue
            local = (path.parent / target.split("#")[0]).resolve()
            if not local.exists():
                issues.append(Issue(idx, ERROR, "失效路径",
                                    f"{'图片' if is_image else '链接'}指向的文件不存在：{target}"))


def check_headings(lines: list[str], in_code: list[bool],
                   issues: list[Issue]) -> set[str]:
    anchors: set[str] = set()
    first_seen: dict[str, int] = {}
    prev_level = 0
    for idx, line in enumerate(lines, 1):
        if in_code[idx - 1]:
            continue
        for html_id in HTML_ID_RE.findall(line):
            anchors.add(html_id)

        match = HEADING_RE.match(line)
        if not match:
            continue
        level = len(match.group(1))
        title = match.group(2).strip()
        if not title:
            continue
        anchors.add(slugify(title))
        if prev_level and level > prev_level + 1:
            issues.append(Issue(idx, WARN, "标题层级",
                                f"从 {prev_level} 级直接跳到 {level} 级，中间少了一级"))
        prev_level = level

        key = title.lower()
        if key in first_seen:
            issues.append(Issue(idx, INFO, "重复标题",
                                f"和 {first_seen[key]} 行的标题重复：{title}"))
        else:
            first_seen[key] = idx
    return anchors


def check_code_fences(lines: list[str], in_code: list[bool],
                      issues: list[Issue]) -> None:
    open_fence: tuple[int, str] | None = None
    for idx, line in enumerate(lines, 1):
        match = FENCE_RE.match(line)
        if not match:
            continue
        if open_fence is None:
            open_fence = (idx, match.group(2).strip())
            lang = open_fence[1]
            if not lang:
                issues.append(Issue(idx, INFO, "代码块", "代码块没有标语言（建议写 bash / git / linux / python 等）"))
            elif lang.lower() not in KNOWN_LANGS:
                issues.append(Issue(idx, INFO, "代码块", f"未知的代码块语言标记：{lang}"))
        else:
            open_fence = None
    if open_fence is not None:
        issues.append(Issue(open_fence[0], ERROR, "代码块",
                            "这个代码块一直没有闭合（缺少结尾的 ```），后面的内容都会被当成代码"))


def check_rules(lines: list[str], in_code: list[bool], issues: list[Issue]) -> None:
    for idx, line in enumerate(lines, 1):
        for pattern, description, suggestion, level in COMMAND_RULES:
            if re.search(pattern, line):
                hint = f"{description}" if suggestion == "—" else f"{description} → 建议写成 {suggestion}"
                issues.append(Issue(idx, level, "命令", hint))
        for pattern, description, suggestion, level in TEXT_RULES:
            if suggestion == "—":
                continue
            if re.search(pattern, line):
                issues.append(Issue(idx, level, "错字", f"{description}（建议：{suggestion}）"))


def check_whitespace(lines: list[str], issues: list[Issue]) -> None:
    blank_run_start = 0
    blank_count = 0
    for idx, line in enumerate(lines, 1):
        if not line.strip():
            if blank_count == 0:
                blank_run_start = idx
            blank_count += 1
        else:
            if blank_count > 3:
                issues.append(Issue(blank_run_start, INFO, "空行",
                                    f"连续 {blank_count} 个空行，可以删掉多余的"))
            blank_count = 0

        if line.endswith("\t"):
            issues.append(Issue(idx, INFO, "行尾", "行尾有多余的 tab"))
        elif line.endswith(" ") and not line.endswith("  "):
            issues.append(Issue(idx, INFO, "行尾", "行尾只有 1 个空格；Markdown 强制换行需要末尾 2 个空格"))
        elif line.endswith("   "):
            issues.append(Issue(idx, INFO, "行尾", "行尾超过 2 个空格"))
    if blank_count > 3:
        issues.append(Issue(blank_run_start, INFO, "空行", f"文件末尾有 {blank_count} 个空行"))


def check_tables(lines: list[str], in_code: list[bool], issues: list[Issue]) -> None:
    expected = None
    for idx, line in enumerate(lines, 1):
        if in_code[idx - 1]:
            continue
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 2:
            cells = len(re.split(r"(?<!\\)\|", stripped)) - 2
            if expected is None:
                expected = cells
            elif cells != expected:
                issues.append(Issue(idx, INFO, "表格",
                                    f"这一行有 {cells} 列，表头是 {expected} 列"))
        else:
            expected = None


def check_credentials(lines: list[str], issues: list[Issue]) -> None:
    for idx, line in enumerate(lines, 1):
        match = CRED_RE.search(line)
        if match:
            issues.append(Issue(idx, ERROR, "口令",
                                f"这里像是明文口令：{match.group(1)}{match.group(2)} —— 建议改成“见密码本”或直接删掉"))
            continue

        # 往上几行里出现过“账号密码为”，这一行又孤零零只有一个口令
        stripped = line.strip()
        if idx < 2 or not SECRET_LINE_RE.match(stripped):
            continue
        lookback = "".join(lines[max(0, idx - 7):idx - 1])
        if "密码" not in lookback and "账号" not in lookback:
            continue
        has_lower = any(c.islower() for c in stripped)
        has_upper = any(c.isupper() for c in stripped)
        has_digit = any(c.isdigit() for c in stripped)
        if has_lower and has_upper and has_digit:
            issues.append(Issue(idx, ERROR, "口令",
                                f"这一行像是明文口令：{stripped} —— 建议改成“见密码本”或直接删掉"))


def check_fullwidth_in_commands(lines: list[str], in_code: list[bool],
                                issues: list[Issue]) -> None:
    for idx, line in enumerate(lines, 1):
        if not in_code[idx - 1]:
            continue
        if CJK_RE.search(line):
            continue  # 中文注释里用全角标点是正常的
        for match in FULLWIDTH_RE.finditer(line):
            issues.append(Issue(idx, WARN, "全角",
                                f"命令行里有全角字符「{match.group()}」：如果是占位符请用尖括号写清楚，"
                                "否则复制到终端会报错"))
            break


# ---------------------------------------------------------------- 主流程

def analyze(path: Path) -> list[Issue]:
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    lines = text.splitlines()
    issues: list[Issue] = []

    in_code: list[bool] = []
    inside = False
    for line in lines:
        match = FENCE_RE.match(line)
        if match:
            in_code.append(True)
            inside = not inside
        else:
            in_code.append(inside)

    anchors = check_headings(lines, in_code, issues)
    check_code_fences(lines, in_code, issues)
    check_links(path, lines, in_code, anchors, issues)
    check_rules(lines, in_code, issues)
    check_whitespace(lines, issues)
    check_tables(lines, in_code, issues)
    check_credentials(lines, issues)
    check_fullwidth_in_commands(lines, in_code, issues)

    issues.sort(key=lambda item: (item.line, LEVEL_ORDER[item.level]))
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="学习笔记体检（只读）")
    parser.add_argument("targets", nargs="*", help="要检查的文件或文件夹，默认检查全部笔记")
    parser.add_argument("--level", choices=["all", "info", "warn", "error"], default="all",
                        help="最低显示级别：info=全部，warn=只看错误和警告，error=只看错误")
    parser.add_argument("--max-per-level", type=int, default=30, help="每个文件每级最多列出几条，默认 30")
    parser.add_argument("--no-color", action="store_true")
    parser.add_argument("--report", help="把同一份结果另存为 UTF-8 文本文件（推荐，避免控制台编码问题）")
    args = parser.parse_args(argv)

    # 某些控制台无法编码个别符号时，宁可显示替换符也不要直接崩掉
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

    lines: list[str] = []

    def emit(text: str = "") -> None:
        lines.append(text)
        print(text)

    def flush() -> None:
        if not args.report:
            return
        report = Path(args.report)
        if not report.is_absolute():
            report = ROOT / report
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # all/info = 全部；warn = 错误+警告；error = 只看错误
    threshold = {"all": 2, "info": 2, "warn": 1, "error": 0}[args.level]
    notes = collect_notes(args.targets)
    if not notes:
        print("没有找到要检查的笔记。")
        return 0

    color = sys.stdout.isatty() and not args.no_color and not args.report
    palette = {ERROR: "\033[31m", WARN: "\033[33m", INFO: "\033[36m"}

    total = {ERROR: 0, WARN: 0, INFO: 0}
    for path in notes:
        rel_path = path.relative_to(ROOT).as_posix()
        issues = [item for item in analyze(path) if LEVEL_ORDER[item.level] <= threshold]
        counts = {level: sum(1 for item in issues if item.level == level) for level in total}
        for level in total:
            total[level] += counts[level]

        if not issues:
            emit(f"\n{rel_path}  {OK_MARK} 没有发现问题")
            continue

        emit(f"\n{rel_path}  {LEVEL_MARK[ERROR]} {counts[ERROR]}  {LEVEL_MARK[WARN]} {counts[WARN]}  {LEVEL_MARK[INFO]} {counts[INFO]}")
        shown = {level: 0 for level in total}
        for item in issues:
            if shown[item.level] >= args.max_per_level:
                continue
            shown[item.level] += 1
            head = f"  L{item.line:<5}"
            if color:
                head = palette[item.level] + head + LEVEL_MARK[item.level] + "\033[0m"
            else:
                head = head + LEVEL_MARK[item.level]
            emit(f"{head} [{item.code}] {item.message}")
        for level in total:
            hidden = counts[level] - shown[level]
            if hidden > 0:
                emit(f"        （还有 {hidden} 条{level}未列出）")

    emit("\n" + "=" * 60)
    emit(f"检查文件：{len(notes)} 个    错误 {total[ERROR]}    警告 {total[WARN]}    提示 {total[INFO]}")
    if total[ERROR]:
        emit("建议先修错误项，尤其是命令拼写和失效的图片/链接。")
    flush()
    return 1 if total[ERROR] else 0


if __name__ == "__main__":
    raise SystemExit(main())
