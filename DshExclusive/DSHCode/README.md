# DSHCode

这里放 AI 用的工具和产物. 自 2026-11-08 起, `DshExclusive/DSHCode/`、`DshExclusive/DSHMemory/`、`DshExclusive/DSHUserMemory/` 三个文件夹一起收在 **`DshExclusive/`** 下面, 仓库根目录只留笔记和备份.

```
D:\Study-notes\
├── 00-项目说明.md
├── Study-Notes\                    ← 笔记(按主题分夹: Git\ Linux\ MarkDown语法\ ...)
├── Bak\                            ← 备份
└── DshExclusive\                   ← DSH 专属区
    ├── DSHCode\        ← 本文件夹
    ├── DSHMemory\
    └── DSHUserMemory\
```

## 协作规则(用户的要求, 每次开工都要遵守)

1. **只读、只提建议**: 默认绝不修改任何 `.md` 笔记源文件, 只说明哪里写错了、哪里意思不对.
2. **要改就先出草稿**: 草稿放 `DshExclusive/DSHCode/drafts/`, 源文件保持不动.
3. **草稿用 git 风格 diff 展示**: `-` 被删掉的行, `+` 新写的行, 无前缀是没动过的上下文, `@@ -旧行号 +新行号 @@` 标位置.
4. **用户点头后才写入源文件**: `apply` 写入前先把源文件另存到 `DshExclusive/DSHCode/backups/`, 写入时还会再问一次 `y/N`.
5. **备份**: `Bak/年.月.日;时.分/`(精确到分钟), 沿用用户原有格式.

## 工具

| 文件 | 作用 |
| --- | --- |
| `scripts/backup.py` | 备份整个工作区到 `Bak/<时间戳>/`, 生成 SHA-256 清单; `--verify` 校验旧备份; `--dry-run` 预览 |
| `scripts/draft.py` | 草稿流: `new` 复制草稿 → 用户改 → `diff` 看差异 → `apply` 确认后写回 |
| `scripts/notes_check.py` | 笔记体检: 命令拼写、常见错字、图片/链接失效、代码块闭合、明文口令、标题跳级 |
| `scripts/show_line.py` | 查某行的原始字符(全角/隐形字符), 输出 ASCII 转义, 不受控制台编码影响 |
| `scripts/habit_scan.py` | 统计写作/标点习惯, 结果喂给 `DshExclusive/DSHUserMemory/` |
| `scripts/compare_backup.py` | **按文件名**对比当前笔记与某份备份, 看用户到底改了哪些文件(目录挪过也能用) |
| `scripts/git_sync.py` | 一键 `add -A` → `commit`(自动写说明) → `push`; 默认只预演, `--yes` 才动手 |
| `scripts/selfcheck.py` | **推送前自查**: 脚本有没有登记、记忆有没有漏更、有没有过时说法、有没有临时文件、Bak 是否还在版本控制里 |
| `reports/` | 审阅/体检报告 |
| `drafts/` | 待确认的草稿 |
| `backups/` | `apply` 写入前的源文件副本 |
| `acl-reports/` | 一次权限诊断的原始报告(结论: 不是权限问题) |

## 用法

在**工作区根目录** `D:\Study-notes` 下执行. 用 `python` 或 `py` 都行, 脚本只依赖标准库.

```powershell
# 1. 备份(自动按当前时间命名, 精确到分钟)
python DshExclusive\DSHCode\scripts\backup.py
python DshExclusive\DSHCode\scripts\backup.py --dry-run      # 只看会备份哪些文件
python DshExclusive\DSHCode\scripts\backup.py --verify "Bak\2026.11.8;11.14"   # 校验旧备份

# 2. 给某个笔记出草稿
python DshExclusive\DSHCode\scripts\draft.py new Git.md

# 3. 用户改完草稿后看差异(git 风格: - 删除 / + 新增)
python DshExclusive\DSHCode\scripts\draft.py diff Git.md DshExclusive\DSHCode\drafts\Git-2026.11.8-11.30.draft.md

# 4. 用户看过差异、同意之后写回源文件
python DshExclusive\DSHCode\scripts\draft.py apply Git.md DshExclusive\DSHCode\drafts\...draft.md
python DshExclusive\DSHCode\scripts\draft.py apply Git.md DshExclusive\DSHCode\drafts\...draft.md --yes

# 5. 笔记体检
python DshExclusive\DSHCode\scripts\notes_check.py                  # 全部笔记
python DshExclusive\DSHCode\scripts\notes_check.py Git.md Linux     # 指定文件/文件夹
python DshExclusive\DSHCode\scripts\notes_check.py --level warn     # 只看错误和警告
# 控制台会吞中文字符时, 用 --report 直接写 UTF-8 报告最稳:
python DshExclusive\DSHCode\scripts\notes_check.py --level warn --report DshExclusive\DSHCode\reports\体检.txt

# 6. 查某一行有没有全角/隐形字符
python DshExclusive\DSHCode\scripts\show_line.py Git.md 185 523 --all-nonascii

# 7. 看手上有哪些草稿
python DshExclusive\DSHCode\scripts\draft.py list

# 8. 提交并推送(默认只预演, 加 --yes 才动手)
python DshExclusive\DSHCode\scripts\git_sync.py
python DshExclusive\DSHCode\scripts\git_sync.py --yes -m "更新 Linux.md 的 desktop 参数说明"
python DshExclusive\DSHCode\scripts\git_sync.py --yes --no-push    # 只提交, 不推

# 9. 推送前自查(用户 2026-11-15 定的规矩: 先自查, 更新完再推)
python DshExclusive\DSHCode\scripts\selfcheck.py
```

## 脚本怎么找根目录(改过, 2026-11-08)

以前靠"同时含 `Bak/` 和 `DshExclusive/DSHCode/`"判断工作区根, 目录结构调整后会失效. 现在三级兜底:

1. 往上找到含 `Bak/` 的目录 → 就是工作区根;
2. 找不到 → 往上找到含 `DshExclusive/` 的目录;
3. 还找不到 → 往上找到含 `00-项目说明.md` 或 `Git.md` 的目录.

工具目录本身按脚本位置推断(`scripts/draft.py` 的上一级就是 `DshExclusive/DSHCode/`), 所以 `DSHCode` 放在哪都能用.

体检/习惯统计的范围: 排除 `Bak`、`.git`、`DshExclusive`、`DSHCode`、`DSHMemory`、`DSHUserMemory` —— 只扫用户的笔记.

## 草稿的安全闸

`draft.py apply` 会读 `drafts/drafts.json` 里的源文件指纹:

- **源文件在起草之后被改过**(指纹不符) → 拒绝写入, 提示重新出草稿;
- **草稿和源文件不是配对关系**(拿 A 的草稿写 B) → 拒绝;
- 确实要强写 → `--force`.

## 跨机器记忆

| 文件夹 | 内容 |
| --- | --- |
| `DshExclusive/DSHMemory/` | AI 的记忆: 发生过什么、文件清单、约定、故障、待确认问题. **从 `DshExclusive/DSHMemory/README.md` 开始读** |
| `DshExclusive/DSHUserMemory/` | 用户的习惯: 标点风格、协作偏好、术语口径 |

换机器时整个工作区拷过去, 那边的 DSH 先读根目录 `00-项目说明.md`, 再读 `DshExclusive/DSHMemory/README.md`, 最后读 `DshExclusive/DSHUserMemory/README.md`.

## 已知环境问题

- 本机 PowerShell 在 DSH 受限沙箱下**启动即失败**(退出码 `0xC0000142`), 受限模式下跑命令要单独授权; 读写文件不受影响.
- 2026-11-08 用权限诊断脚本查过 `D:\Study-notes`, 结论 `NOT_THIS_CLASS`: 权限正常, 没有外部应用包权限项, **不是 ACL 问题**. 原始报告在 `acl-reports/`.
- `glob` 工具看不到 `.git` 内部, 判断"是不是 git 仓库"要用 `Test-Path .git` 或 `git status`.
