#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查看某几行的“原始字符”，专门用来排查看不见的全角字符、特殊连字符、零宽字符。

用法：
    python DSHCode/scripts/show_line.py Git.md 185 523
    python DSHCode/scripts/show_line.py Linux/Linux.md 510 --all-nonascii

输出用 ASCII 转义（ascii()），所以不受控制台编码影响，任何终端都能看清。
"""

from __future__ import annotations

import argparse
import unicodedata
from pathlib import Path


def describe(char: str) -> str:
    name = unicodedata.name(char, "UNKNOWN")
    code = f"U+{ord(char):04X}"
    return f"{ascii(char)} {code} {name}"


def main() -> int:
    parser = argparse.ArgumentParser(description="查看某一行的原始字符")
    parser.add_argument("file")
    parser.add_argument("lines", nargs="+", type=int, help="行号，可以写多个")
    parser.add_argument("--all-nonascii", action="store_true",
                        help="逐字列出所有非 ASCII 字符及其 Unicode 名称")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.is_file():
        print(f"文件不存在：{path}")
        return 1

    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    rows = text.splitlines()

    for number in args.lines:
        if not 1 <= number <= len(rows):
            print(f"L{number}: 超出范围（文件共 {len(rows)} 行）")
            continue
        line = rows[number - 1]
        print(f"L{number}: {ascii(line)}")
        if args.all_nonascii:
            for char in line:
                if ord(char) > 127:
                    print(f"        {describe(char)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
