---
name: file-organization
description: Use when organizing, cleaning, or managing files and directories - including sorting files by type, clearing cache/temp files, archiving old files, or decluttering folders
trigger: "整理文件|清理缓存|分类文件|文件管理|自动归档|整理.*文件夹|清理.*垃圾|归档.*文件|删除.*重复"
tools: [file-read, file-write, bash, glob, grep]
user-invocable: true
languages: [zh, en]
categories: [文件管理, 自动化, 整理, file-management]
version: 1.0.0
author: OpenClaw Community
license: MIT
---

# 文件智能整理 (File Organization)

智能扫描、分类、清理和归档文件，让你的文件系统保持整洁有序。

**适用场景**：
- 桌面/下载文件夹堆积了大量文件
- 需要清理缓存、临时文件、重复文件
- 想按类型/日期/项目自动分类文件
- 旧文件需要归档或删除

**安全设计**：
- ✅ 自动识别并安全删除缓存/临时文件
- ⚠️ 重要文件移动前必须人工确认
- 🔄 删除的文件先进入隔离区（可恢复）
- 📝 完整的操作日志记录

## 使用方式

### 快速开始

```bash
# 整理桌面
openclaw skills run file-organization --target ~/Desktop

# 清理下载文件夹
openclaw skills run file-organization --target ~/Downloads --mode clean

# 智能分类并归档
openclaw skills run file-organization --target ~/Documents --mode organize

# 预览模式（不实际执行）
openclaw skills run file-organization --target ~/Desktop --dry-run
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

## 工作流程

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│   扫描目标   │ -> │  分析分类   │ -> │  生成方案   │
│   目录      │    │  标记文件   │    │  预览确认   │
└─────────────┘    └─────────────┘    └─────────────┘
                                              │
┌─────────────┐    ┌─────────────┐    ┌─────▼───────┐
│   执行操作   │ <- │  用户确认   │ <- │  展示方案   │
│  移动/删除   │    │  调整规则   │    │  统计信息   │
└─────────────┘    └─────────────┘    └─────────────┘
```

## 功能模块

### 1. 智能扫描 (Scanner)

递归扫描目录，收集文件元数据：
- 文件类型和扩展名
- 大小和修改时间
- 重复文件检测（SHA256 哈希）
- 访问频率统计

### 2. 智能分类 (Categorizer)

基于多维度规则自动分类：

| 类别 | 识别规则 | 默认目标位置 |
|------|----------|-------------|
| 图片 | jpg, png, gif, webp, 截图, IMG_ | Pictures/Organized/YYYY-MM/ |
| 文档 | pdf, doc, xls, ppt, txt, md | Documents/{type}/ |
| 媒体 | mp4, mp3, mov, avi | Media/{subtype}/ |
| 安装包 | exe, msi, dmg, pkg | Archives/Installers/ |
| 压缩包 | zip, rar, 7z | Archives/ |
| 代码 | py, js, ts, java | 保持原位置，仅整理项目 |
| 临时文件 | tmp, temp, cache, ~$* | 隔离区/删除 |

### 3. 安全清理 (Cleaner)

自动识别并安全清理：

**自动删除**（无需确认）：
- 系统缓存文件（.DS_Store, Thumbs.db）
- Python 字节码（__pycache__, *.pyc）
- 临时文件（*.tmp, *.temp）
- 空文件夹

**需要确认**：
- 重复文件
- 超过 N 天的旧文件
- 大文件（>100MB）

### 4. 整理执行 (Organizer)

- **预览模式**：展示操作清单，不实际执行
- **备份机制**：移动前创建索引备份
- **隔离区**：删除的文件先移入 `.quarantine/`
- **日志记录**：所有操作写入 `operations.log`

## 配置文件

### 默认规则 (`rules/default-categories.yaml`)

```yaml
categories:
  images:
    name: "图片"
    extensions: [jpg, jpeg, png, gif, webp, svg, bmp, heic, raw]
    patterns: [screenshot, '屏幕截图', IMG_, DSC_, 微信图片, QQ图片]
    dest: "Pictures/Organized/{date:YYYY-MM}/"
    organize_by_date: true

  documents:
    name: "文档"
    extensions: [pdf, doc, docx, txt, md, xls, xlsx, ppt, pptx, csv]
    dest: "Documents/{subtype}/"
    subtypes:
      pdf: PDF
      doc: Word
      xls: Excel

  media:
    name: "媒体"
    video: [mp4, mov, avi, mkv, flv]
    audio: [mp3, flac, wav, m4a, ogg]
    dest: "Media/{subtype}/{date:YYYY}/"

  temp:
    name: "临时文件"
    extensions: [tmp, temp, cache, bak, old]
    patterns: ['~$', .DS_Store, Thumbs.db, desktop.ini]
    action: quarantine  # 或 delete
    auto_clean: true
```

### 清理规则 (`rules/cleanup-patterns.yaml`)

```yaml
# 自动清理模式（无需确认）
auto_clean:
  cache_patterns:
    - "**/__pycache__/**"
    - "**/*.pyc"
    - "**/.DS_Store"
    - "**/Thumbs.db"
    - "**/._*"
    - "**/*~"
  
  temp_patterns:
    - "**/*.tmp"
    - "**/*.temp"
    - "**/~$*"
    
  empty_folders: true
  
# 需要确认的模式
needs_confirm:
  old_files:
    max_age_days: 30
    min_size_mb: 10
  
  duplicates:
    check_hash: true
    keep_newest: true
  
# 保护目录（永不处理）
protected:
  - "**/.git/**"
  - "**/node_modules/**"
  - "**/.claude/**"
  - "**/.openclaw/**"
```

## 示例场景

### 场景 1：整理凌乱的桌面

用户说："帮我整理桌面"

执行过程：
1. 扫描 Desktop 目录（发现 47 个文件）
2. 分类识别：
   - 12 张截图 → Desktop/Screenshots/2025-01/
   - 5 个 PDF 文档 → Desktop/Documents/PDF/
   - 3 个安装包 → 询问是否保留
   - 8 个临时文件 → 自动清理
   - 19 个其他文件 → 保持不动
3. 展示预览："将移动 17 个文件，删除 8 个临时文件"
4. 用户确认后执行
5. 生成报告："整理完成，释放了 234MB 空间"

### 场景 2：清理下载文件夹

用户说："清理下载文件夹里的旧文件"

执行过程：
1. 扫描 Downloads（发现 2.3GB 文件）
2. 识别可清理项：
   - 5 个重复的下载 → 保留最新
   - 15 个 .crdownload 未完成下载 → 删除
   - 3 个超过 90 天的安装包 → 询问
   - 12 个临时解压文件 → 删除
3. 执行清理
4. 报告："释放了 1.8GB 空间"

### 场景 3：归档旧项目

用户说："把去年的项目归档"

执行过程：
1. 扫描 Projects 目录
2. 找出 2024 年的项目文件夹（超过 6 个月未修改）
3. 压缩为 .tar.gz
4. 移动到 Archives/2024/
5. 更新项目索引

### 场景 4：恢复整理操作

用户说："刚才的整理好像搞错了，能恢复吗？"

执行过程：
1. 列出可用的快照
   ```bash
   python organizer.py --list-snapshots
   ```
2. 恢复到整理前的状态
   ```bash
   python organizer.py ~/Desktop --undo
   ```
3. 确认文件已恢复
4. 显示恢复报告

## 技术细节

### 脚本调用方式

```bash
# 基础用法
python {baseDir}/scripts/organizer.py --target <路径> [选项]

# 选项
--mode {scan,clean,organize,smart}  # 工作模式
--dry-run                           # 预览模式
--config <配置文件>                  # 自定义规则
--max-age <天数>                     # 最大保留天数
--min-size <MB>                      # 最小文件大小
--log-level {debug,info,warning}    # 日志级别
```

### 输出格式

```json
{
  "scan_summary": {
    "total_files": 47,
    "total_size": "2.3GB",
    "categories": {
      "images": 12,
      "documents": 8,
      "temp": 15
    }
  },
  "operations": [
    {
      "action": "move",
      "source": "Desktop/screenshot.png",
      "target": "Pictures/Organized/2025-01/screenshot.png",
      "reason": "图片分类"
    },
    {
      "action": "delete",
      "source": "Desktop/temp.tmp",
      "reason": "临时文件"
    }
  ],
  "space_reclaimed": "234MB"
}
```

## 注意事项

1. **首次使用建议**：先用 `--dry-run` 预览，确认无误后再执行
2. **重要文件**：默认不会移动代码项目、隐藏配置文件
3. **误删恢复**：删除的文件在 `.quarantine/` 中保留 7 天
4. **日志查看**：操作记录在 `{baseDir}/logs/operations.log`

## 故障排除

| 问题 | 解决方案 |
|------|----------|
| 权限不足 | 以管理员身份运行或修改目标目录权限 |
| 文件被占用 | 关闭占用该文件的程序后重试 |
| 规则不匹配 | 编辑 `rules/default-categories.yaml` 添加自定义规则 |
| 误删文件 | 从 `.quarantine/` 目录手动恢复 |

## 相关技能

- **file-search**: 高级文件搜索
- **file-sync**: 文件同步备份
- **disk-cleanup**: 磁盘空间分析
