# 文件智能整理 (File Organization Skill)

🗂️ 一个为 OpenClaw 设计的智能文件管理技能，自动扫描、分类、清理和归档文件。

## 功能特性

| 功能 | 描述 |
|------|------|
| 📁 **智能扫描** | 递归扫描目录，分析文件类型、大小、修改时间 |
| 🏷️ **自动分类** | 基于扩展名、文件名模式智能分类 |
| 🧹 **安全清理** | 自动识别缓存、临时文件，支持隔离区恢复 |
| 📦 **批量归档** | 按日期、类型自动归档，保持目录整洁 |
| 🔍 **重复检测** | SHA256 哈希比对，找出重复文件 |
| ⏰ **定时任务** | 支持通过 HEARTBEAT.md 配置自动执行 |

## 支持的文件类型

- 📸 **图片**: JPG, PNG, GIF, WebP, HEIC, RAW...
- 📄 **文档**: PDF, Word, Excel, PowerPoint, Markdown...
- 🎬 **视频**: MP4, MOV, AVI, MKV...
- 🎵 **音频**: MP3, FLAC, WAV, M4A...
- 📦 **压缩包**: ZIP, RAR, 7Z, TAR...
- 💾 **安装包**: EXE, MSI, DMG, APK...
- 📝 **代码**: Python, JavaScript, Java, Go...（默认不移动）
- 🗑️ **临时文件**: 自动识别并清理

## 快速开始

### 1. 安装

将本技能复制到 OpenClaw 的 skills 目录：

```bash
# 克隆到 OpenClaw skills 目录
cd ~/.openclaw/skills
git clone https://github.com/yourusername/file-organization.git

# 或直接复制
cp -r file-organization ~/.openclaw/skills/
```

### 2. 预览模式（推荐首次使用）

```bash
# 查看将执行的操作，不实际修改文件
python scripts/organizer.py ~/Desktop --dry-run
```

### 3. 执行整理

```bash
# 智能模式（自动处理常见情况）
python scripts/organizer.py ~/Desktop --mode smart

# 仅清理缓存
python scripts/organizer.py ~/Downloads --mode clean

# 完整整理
python scripts/organizer.py ~/Documents --mode organize
```

## OpenClaw 集成

### 直接调用

在 OpenClaw 聊天中直接说：

```
帮我整理桌面
清理下载文件夹
归档旧项目
```

### 定时任务

在 `HEARTBEAT.md` 中添加：

```markdown
## 每周自动整理桌面
- cron: "0 9 * * 1"
- skill: file-organization
- args: --target ~/Desktop --mode smart

## 每月清理下载文件夹
- cron: "0 10 1 * *"
- skill: file-organization
- args: --target ~/Downloads --mode clean --max-age 30
```

### 自定义规则

创建 `~/.openclaw/memory/file-organization/rules.yaml`：

```yaml
categories:
  my_documents:
    name: "我的工作文档"
    extensions: [.pdf, .docx]
    patterns: ["report", "summary"]
    dest_pattern: "Work/Documents/{date:YYYY}/"
```

## 目录结构

```
file-organization/
├── SKILL.md                    # 技能主文件
├── README.md                   # 本文件
├── scripts/
│   ├── organizer.py           # 主控脚本 ⭐ 入口
│   ├── scanner.py             # 文件扫描器
│   ├── categorizer.py         # 智能分类器
│   └── cleaner.py             # 清理器
├── rules/
│   ├── default-categories.yaml  # 默认分类规则
│   └── cleanup-patterns.yaml    # 清理规则配置
└── resources/
    └── templates/              # 输出模板
```

## 命令行用法

### 基本用法

```bash
python scripts/organizer.py <目标目录> [选项]
```

### 选项

| 选项 | 说明 | 示例 |
|------|------|------|
| `-m, --mode` | 工作模式: scan/clean/organize/smart | `--mode smart` |
| `--dry-run` | 预览模式，不实际执行 | `--dry-run` |
| `-c, --config` | 自定义规则配置文件 | `-c my-rules.yaml` |
| `--base-dir` | 基础目录（默认: 用户主目录） | `--base-dir /home/user` |
| `-o, --output` | 导出详细报告 | `-o report.json` |
| `-y, --yes` | 自动确认所有操作 | `--yes` |
| `-v, --verbose` | 显示详细日志 | `--verbose` |
| `--undo` | 恢复快照（可指定 ID） | `--undo` 或 `--undo 20260407_103019` |
| `--list-snapshots` | 列出所有可用快照 | `--list-snapshots` |
| `--no-learn` | 不学习新的用户偏好 | `--no-learn` |
| `--no-apply-prefs` | 不应用已学习的偏好 | `--no-apply-prefs` |

### 示例

```bash
# 预览桌面整理
python scripts/organizer.py ~/Desktop --dry-run

# 清理下载文件夹（保留30天内的文件）
python scripts/organizer.py ~/Downloads --mode clean --max-age 30

# 整理文档（使用自定义配置）
python scripts/organizer.py ~/Documents --config my-rules.yaml -o doc-report.json

# 列出所有快照
python scripts/organizer.py --list-snapshots

# 恢复最近的整理操作
python scripts/organizer.py ~/Desktop --undo

# 预览恢复（不实际执行）
python scripts/organizer.py ~/Desktop --undo --dry-run
```

## 工作模式

| 模式 | 描述 | 适用场景 |
|------|------|----------|
| **scan** | 仅扫描分析，不执行操作 | 查看目录结构 |
| **clean** | 仅清理缓存和临时文件 | 快速清理空间 |
| **organize** | 完整整理，移动文件到分类目录 | 全面整理 |
| **smart** | 智能模式：自动处理常见情况 | 日常使用 |

## 安全机制

1. **隔离区**: 删除的文件先移入 `.quarantine/`，可恢复
2. **预览模式**: `--dry-run` 先查看将执行的操作
3. **保护目录**: 自动跳过 `.git`, `.claude`, `.ssh` 等重要目录
4. **确认机制**: 大文件、旧文件默认需要确认

## 自定义规则

### 分类规则

编辑 `rules/default-categories.yaml`：

```yaml
categories:
  photos:
    name: "照片"
    extensions: [.jpg, .png]
    patterns: ["IMG_", "DSC_"]
    dest_pattern: "Pictures/Photos/{date:YYYY-MM}/"
    organize_by_date: true
```

### 清理规则

编辑 `rules/cleanup-patterns.yaml`：

```yaml
auto_clean:
  cache_files:
    - ".DS_Store"
    - "Thumbs.db"
  
needs_confirm:
  old_files_days: 30
  large_files_mb: 100
```

## 常见问题

### Q: 误删了文件怎么办？

A: 删除的文件会先移入隔离区 `~/.quarantine/file-organization/`，可以手动恢复。

### Q: 如何排除某些目录？

A: 在 `rules/cleanup-patterns.yaml` 的 `protected.paths` 中添加。

### Q: 支持 Windows 吗？

A: 支持 Windows、macOS 和 Linux。

### Q: 可以定时自动执行吗？

A: 可以，通过 OpenClaw 的 HEARTBEAT.md 配置定时任务。

## 开发计划

- [x] 基础扫描功能
- [x] 智能分类引擎
- [x] 安全清理机制
- [x] 隔离区恢复
- [x] 重复文件检测
- [ ] OCR 内容识别
- [ ] 压缩归档功能
- [ ] Web 界面

## 贡献

欢迎提交 Issue 和 PR！

## Memory 用户偏好

文件整理技能会自动学习用户的文件放置习惯，并在后续整理中应用这些偏好。

### 偏好学习

每次整理完成后，技能会自动：
1. 记录文件放置位置
2. 提取文件名模式（扩展名、前缀、关键词）
3. 生成个性化偏好规则
4. 计算置信度（使用次数越多越可靠）

### 查看偏好

```bash
# 查看偏好统计
python scripts/memory.py --stats

# 列出所有偏好规则
python scripts/memory.py --list-prefs

# 测试文件匹配
python scripts/memory.py --test-file "IMG_1234.jpg"
```

### 存储位置

```
~/.openclaw/memory/
├── file-organization-prefs.json      # 用户偏好规则
└── file-organization-history.jsonl   # 放置历史记录
```

### 禁用学习

```bash
# 整理时不学习新偏好
python scripts/organizer.py ~/Desktop --no-learn

# 整理时不应用已有偏好
python scripts/organizer.py ~/Desktop --no-apply-prefs
```

## 许可证

MIT License

## 相关项目

- [OpenClaw](https://github.com/openclaw/openclaw) - AI 智能体框架
- [Superpowers](https://github.com/obra/superpowers) - Claude Code 技能库

---

Made with ❤️ for OpenClaw Community
