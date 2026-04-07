# Release v1.0.0 - File Organization Skill for OpenClaw

## 🎉 首次发布

这是一个为 [OpenClaw](https://github.com/openclaw) 框架设计的智能文件管理 Skill，提供安全、智能的文件整理能力。

---

## ✨ 核心功能

### 📁 智能扫描
- 递归扫描目录结构
- 识别文件类型、大小、修改时间
- 检测重复文件（SHA256 哈希比对）
- 支持隐藏文件扫描

### 🏷️ 自动分类
- 基于扩展名智能分类
- 支持图片、文档、视频、音频、压缩包、代码等类型
- 可配置的分类规则（YAML）
- 日期目录格式化（YYYY-MM）

### 🧹 安全清理
- 自动识别缓存、临时文件
- 隔离区机制（可恢复）
- 空目录自动清理
- 重复文件检测与处理

### 📦 批量归档
- 按日期、类型自动归档
- 保持目录整洁
- 预览模式先查看后执行

### 🔄 一键 Undo
- 整理前自动创建快照
- 支持 `--undo` 恢复
- 快照保留最近 10 个版本
- `--dry-run` 预览恢复操作

### 🧠 Memory 用户偏好
- 自动学习文件放置习惯
- 从文件名提取模式（扩展名、前缀、关键词）
- 置信度系统（使用次数越多越可靠）
- 个性化推荐

### 🛡️ 项目目录保护
- 自动识别代码项目（Python/Node.js/Rust/Go/Java 等）
- 保护源代码、配置、资源目录
- 只整理项目根目录以上的文件
- `--force-organize-projects` 可选绕过保护

---

## 🚀 快速开始

### 安装

```bash
# 克隆到 OpenClaw skills 目录
cd ~/.openclaw/skills
git clone https://github.com/YOUR_USERNAME/openclaw-file-organization.git

# 或直接复制到任意目录使用
cd openclaw-file-organization/scripts
```

### 基本用法

```bash
# 预览模式（推荐首次使用）
python organizer.py ~/Desktop --dry-run

# 智能整理
python organizer.py ~/Downloads --mode smart

# 仅清理缓存
python organizer.py ~/Documents --mode clean

# 完整整理（自动确认）
python organizer.py ~/Desktop --mode organize --yes
```

### 高级功能

```bash
# 恢复快照
python organizer.py ~/Desktop --undo

# 列出所有快照
python organizer.py --list-snapshots

# 不学习新偏好
python organizer.py ~/Desktop --no-learn

# 查看偏好统计
python memory.py --stats
```

---

## 📊 支持的文件类型

| 分类 | 扩展名 |
|------|--------|
| 图片 | jpg, jpeg, png, gif, webp, svg, bmp, heic, raw |
| 文档 | pdf, doc, docx, txt, md, xls, xlsx, ppt, pptx |
| 视频 | mp4, mov, avi, mkv, flv, wmv |
| 音频 | mp3, flac, wav, m4a, aac, ogg |
| 压缩包 | zip, rar, 7z, tar, gz, bz2 |
| 代码 | py, js, ts, java, cpp, c, go, rs, html, css |
| 安装包 | exe, msi, dmg, apk, deb, rpm |

---

## ⚙️ 工作模式

| 模式 | 描述 | 适用场景 |
|------|------|----------|
| **scan** | 仅扫描分析，不执行操作 | 查看目录结构 |
| **clean** | 仅清理缓存和临时文件 | 快速清理空间 |
| **organize** | 完整整理，移动文件到分类目录 | 全面整理 |
| **smart** | 智能模式：自动处理常见情况 | 日常使用（推荐） |

---

## 🛡️ 安全机制

1. **隔离区**: 删除的文件先移入 `~/.quarantine/`，可随时恢复
2. **预览模式**: `--dry-run` 先查看将执行的操作
3. **快照备份**: 整理前自动创建可恢复的快照
4. **保护目录**: 自动跳过 `.git`, `.claude`, `.ssh` 等重要目录
5. **项目保护**: 自动识别并保护代码项目目录
6. **确认机制**: 大文件、旧文件默认需要确认

---

## 📁 目录结构

```
openclaw-file-organization/
├── scripts/
│   ├── organizer.py      # 主控脚本 ⭐ 入口
│   ├── scanner.py        # 文件扫描器
│   ├── categorizer.py    # 智能分类器
│   ├── cleaner.py        # 清理器
│   ├── snapshot.py       # 快照管理
│   ├── memory.py         # 用户偏好学习
│   └── project_detector.py  # 项目目录检测
├── rules/
│   ├── default-categories.yaml  # 默认分类规则
│   └── cleanup-patterns.yaml    # 清理规则配置
├── README.md             # 详细文档
├── requirements.txt      # 依赖列表
└── .gitignore           # Git 忽略规则
```

---

## 🔧 配置说明

### 自定义分类规则

编辑 `rules/default-categories.yaml`：

```yaml
categories:
  my_documents:
    name: "我的工作文档"
    extensions: [.pdf, .docx]
    patterns: ["report", "summary"]
    dest_pattern: "Work/Documents/{date:YYYY}/"
```

### 自定义清理规则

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

---

## 🧪 测试覆盖

- [x] 扫描文件类型识别
- [x] 项目目录自动检测
- [x] 项目文件保护机制
- [x] 快照创建与恢复
- [x] Memory 偏好学习
- [x] 预览模式
- [x] 实际执行流程
- [x] 隔离区文件恢复
- [x] 重复文件检测
- [x] 命令行参数解析

---

## 📋 系统要求

- Python 3.8+
- 操作系统: Windows / macOS / Linux
- 依赖: 纯标准库（无需额外安装）

---

## 🤝 贡献

欢迎提交 Issue 和 PR！

### 待实现功能

- [ ] OCR 图片内容识别
- [ ] 压缩归档功能
- [ ] Web 界面
- [ ] 定时任务集成

---

## 📄 许可证

MIT License

---

## 🙏 致谢

感谢 OpenClaw 社区提供的框架和灵感。

## 🔗 相关项目

- [OpenClaw](https://github.com/openclaw) - AI 智能体框架
- [Claude Code](https://claude.ai/code) - AI 编程助手

---

**Made with ❤️ for the OpenClaw Community**
