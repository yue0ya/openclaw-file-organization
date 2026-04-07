# 文件智能整理技能 - 问题追踪与优化

> 本文档记录已知问题、修复状态和优化建议

---

## 🐛 已修复问题

### Issue #1: 移动文件时文件名丢失 🔴

**状态**: ✅ 已修复 (2026-04-07)

**问题描述**:
- 代码将目标目录直接作为文件路径使用
- 原文件名丢失，目录名变成了文件名
- 多个文件时会互相覆盖

**错误现象**:
```
❌ file1.txt → 被移动到 ~/Documents/Text/ （变成了目录）
❌ screenshot.png → 被重命名为 YYYY-MM
```

**修复方案**:
```python
# 修复前 (categorizer.py:228-229)
target = self.base_dir / dest
return target.resolve()

# 修复后
target_dir = self.base_dir / dest
target_path = target_dir / filename  # 目录 + 原文件名
return target_path.resolve()
```

**修复文件**: `scripts/categorizer.py`

---

### Issue #2: 日期格式解析错误 🟡

**状态**: ✅ 已修复 (2026-04-07)

**问题描述**:
- 默认规则使用人类可读格式 `YYYY-MM`
- Python `strftime()` 需要使用格式码 `%Y-%m`
- 导致创建名为 `YYYY-MM` 的文件而非 `2026-04/` 目录

**错误现象**:
```
❌ dt.strftime('YYYY-MM') 输出字面量 'YYYY-MM'
❌ 目录名错误：Pictures/Organized/YYYY-MM/
```

**修复方案**:
```python
# 新增 _convert_date_format 方法
DATE_FORMAT_MAP = {
    'YYYY': '%Y',
    'MM': '%m',
    'DD': '%d',
    'HH': '%H',
    'mm': '%M',
    'ss': '%S',
}

def _convert_date_format(self, fmt: str) -> str:
    for human, code in DATE_FORMAT_MAP.items():
        fmt = fmt.replace(human, code)
    return fmt
```

**支持格式**:
| 人类可读 | strftime | 输出示例 |
|---------|----------|---------|
| YYYY | %Y | 2026 |
| MM | %m | 04 |
| DD | %d | 06 |
| YYYY-MM | %Y-%m | 2026-04 |

**修复文件**: `scripts/categorizer.py`

---

### Issue #3: .DS_Store 等隐藏文件未处理 🟡

**状态**: ✅ 已修复 (2026-04-07)

**问题描述**:
- `FileScanner` 设置了 `include_hidden=False`
- 导致 `.DS_Store`、`.Thumbs.db` 等缓存文件被完全忽略
- 这些文件留在原地未被清理

**修复方案**:
```python
# 1. scanner.py:93 - 修改默认值为 True
include_hidden: bool = True  # 确保能扫描到 .DS_Store

# 2. scanner.py:113-125 - 改进 _is_temp_file 方法
# 使用 fnmatch 支持通配符匹配
import fnmatch

# 3. organizer.py:99 - 同步修改
include_hidden=True
```

**安全说明**:
- 虽然扫描隐藏文件，但受保护目录（.git, .ssh 等）仍被排除
- 只有被识别为临时/缓存的隐藏文件才会被处理

**修复文件**:
- `scripts/scanner.py`
- `scripts/organizer.py`

---

## 🎯 优化建议（来自 Word 文档）

### 短期优化（1-2周）

#### 1. 整理前快照 + 一键 Undo ⭐⭐⭐⭐⭐
**优先级**: 最高

**功能描述**:
- 整理前自动保存目录结构快照
- 支持一键恢复到整理前的状态
- 快照保存到 `~/.openclaw/memory/file-organization-snapshots/`

**实现思路**:
```python
# 快照格式
{
  "timestamp": "2026-04-07T00:00:00",
  "target_path": "/home/user/Desktop",
  "snapshot": [
    {
      "path": "file1.txt",
      "original_path": "/home/user/Desktop/file1.txt",
      "size": 1024,
      "hash": "abc123..."
    }
  ]
}

# Undo 流程
1. 读取最近的快照
2. 将文件移回原位置
3. 删除新创建的空目录
```

**验收标准**:
- [ ] 整理前自动创建快照
- [ ] 提供 `--undo` 命令行选项
- [ ] 能完整恢复到整理前状态
- [ ] 快照保留最近 10 个版本

---

#### 2. Memory 记录用户偏好 ⭐⭐⭐⭐
**优先级**: 高

**功能描述**:
- 记录用户的手动调整
- 学习用户的文件放置习惯
- 下次自动应用学习到的偏好

**Memory 结构**:
```
~/.openclaw/memory/
├── file-organization-prefs.json      # 用户偏好
├── file-organization-history.json    # 操作历史
└── file-organization-stats.json      # 使用统计
```

**偏好记录示例**:
```json
{
  "rules": [
    {
      "pattern": "*report.pdf",
      "action": "move",
      "target": "Work/Reports/",
      "count": 3,
      "last_used": "2026-04-07"
    }
  ],
  "exclusions": [
    "/home/user/Downloads/KeepThis/",
    "*.exe"
  ]
}
```

---

#### 3. 项目目录智能识别 ⭐⭐⭐⭐
**优先级**: 高
**状态**: ✅ 已实现 (2026-04-07)

**功能描述**:
- 自动识别代码项目目录
- 项目目录内的文件保持不动
- 只整理项目根目录以上的文件

**实现文件**:
- `scripts/project_detector.py` - 项目检测模块
- `scripts/organizer.py` - 集成项目保护逻辑

**功能特性**:
- ✅ 支持 10 种项目类型检测 (Python, Node.js, Rust, Go, Java, Ruby, PHP, Flutter, Unity, Git)
- ✅ 自动识别项目签名文件 (package.json, requirements.txt 等)
- ✅ 保护项目源代码、配置、资源目录
- ✅ 命令行选项 `--force-organize-projects` 可绕过保护
- ✅ 扫描时显示发现的项目列表

**识别规则**:
```python
PROJECT_SIGNATURES = {
    ProjectType.PYTHON: {
        'files': ['requirements.txt', 'setup.py', 'pyproject.toml', ...],
        'dirs': [],
        'weight': 1.0
    },
    ProjectType.NODE_JS: {
        'files': ['package.json', 'package-lock.json', 'yarn.lock', ...],
        'dirs': ['node_modules'],
        'weight': 1.0
    },
    ...
}
```

**使用方法**:
```bash
# 默认模式（保护项目目录）
python organizer.py ~/Desktop

# 强制整理项目内文件
python organizer.py ~/Desktop --force-organize-projects

# 仅检测项目
python project_detector.py ~/Projects --scan-depth 2
```

---

#### 4. 简单的配置文件 ⭐⭐⭐
**优先级**: 中

**配置文件位置**: `~/.openclaw/memory/file-organization-config.yaml`

**配置示例**:
```yaml
# 排除规则
exclusions:
  paths:
    - "**/node_modules/**"
    - "**/.git/**"
  extensions:
    - ".exe"
    - ".msi"

# 自定义分类
custom_categories:
  work_reports:
    name: "工作汇报"
    patterns: ["*report*", "*总结*"]
    dest: "Work/Reports/{date:%Y-%m}/"

# 规则优先级调整
rule_priority:
  - documents
  - images
  - work_reports
  - media_video
```

---

### 中期优化（1-2月）

#### 5. 文件内容理解 ⭐⭐⭐⭐
使用 OCR 和文档解析理解文件内容，实现智能分类

**技术方案**:
| 模块 | 技术 |
|------|------|
| OCR 图片内容 | Tesseract / 飞书 OCR |
| 文档标题提取 | PyPDF2, python-docx |
| 代码项目分析 | 检查项目文件 |

**使用场景**:
- 截图中有"合同"→ 移动到 Documents/Contracts/
- PDF 标题是"2026年度报告"→ 移动到 Work/AnnualReports/

---

#### 6. 上下文感知整理 ⭐⭐⭐⭐
根据时间、项目、使用频率等上下文智能决策

**时间上下文**:
```python
# 12 月的照片 → Christmas 目录
if file.month == 12 and 'photo' in category:
    dest = f"Photos/Christmas-{file.year}/"

# 周一的工作文档 → Work/Weekly/
if file.weekday == 0 and 'document' in category:
    dest = "Work/Weekly/"
```

**项目上下文**:
```python
# 文件在 tcm-embedding/ 目录内 → 保持不动
if '/tcm-embedding/' in file.path:
    action = 'keep'
```

**使用频率上下文**:
```python
# 3 天内打开过 → 保留
# 1 年没打开过 → 可以归档
```

---

#### 7. 与其他技能联动 ⭐⭐⭐
| 联动技能 | 用途 |
|---------|------|
| lark-calendar | "下周三开会，这几个文档别归档" |
| lark-task | "有'整理照片'待办，优先级提高" |
| lark-doc | "这个 PDF 已上传飞书，本地可以归档" |
| feishu-im | 整理完成后发送飞书通知 |

---

#### 8. 可视化整理报告 ⭐⭐⭐
**报告内容**:
- 整理前后对比图（目录树）
- 空间释放统计（相当于 X 张照片）
- 分类分布图（饼图）
- 操作时间线

**输出格式**:
- 终端 ASCII 图表
- HTML 报告（可选）
- 飞书卡片消息

---

### 长期优化（3-6月）

#### 9. 预测性整理 ⭐⭐⭐⭐
自动检测用户的文件整理模式，推荐新的分类规则

**示例**:
```
🤖：我发现你最近下载了 5 篇 arXiv 论文
🤖：要不要我帮你创建 Papers/arXiv/ 目录？
🤖：以后类似文件自动放到那里？
```

---

#### 10. 对话式交互 ⭐⭐⭐⭐
```
用户：帮我整理一下桌面

🤖：好的！让我先看看...
   发现：
   - 12 张截图，最近 1 周
   - 5 个 PDF，其中 2 个工作文档
   - 3 个 2025 年的旧安装包

🤖：我建议：
   1. 截图 → Pictures/2026-04/
   2. 工作 PDF → Work/Documents/
   3. 旧安装包 → 隔离区

🤖：这样可以吗？或者你想调整哪个？
```

---

#### 11. 多版本备份和增量整理 ⭐⭐⭐
- 整理前完整备份（可选）
- 增量整理（只处理新文件）
- 整理计划对比（这次 vs 上次）

---

## 📊 优先级实施路线图

### 第一阶段（本周）- 安全感
- [x] Bug 1 & 2 修复（已完成 ✅）
- [ ] 整理前快照 + 一键 Undo
- [ ] 项目目录智能识别

### 第二阶段（下周）- 懂用户
- [ ] Memory 记录用户偏好
- [ ] 简单的配置文件
- [x] 日期格式自动转换（已完成 ✅）

### 第三阶段（下月）- 更智能
- [ ] 上下文感知整理
- [ ] 可视化整理报告
- [ ] 与其他技能联动

### 第四阶段（3个月）- 超智能
- [ ] 文件内容理解
- [ ] 预测性整理
- [ ] 对话式交互

---

## 📝 测试记录

### 测试环境
- **日期**: 2026-04-07
- **版本**: v1.0.0-fixed
- **测试目录**: `/tmp/test-organize/`

### 测试结果
| 指标 | 数值 |
|------|------|
| 扫描文件数 | 13 个 |
| 识别临时文件 | 4 个 |
| 识别重复文件 | 2 个 |
| 移动文件 | 8 个 |
| 隔离文件 | 3 个 |
| 保留文件 | 2 个 |
| 删除空目录 | 1 个 |

### 修复验证
- [x] 文件名保留正确
- [x] 日期目录格式正确（2026-04/）
- [x] .DS_Store 被正确隔离

---

## 🔗 相关资源

- **安装位置**: `~/.openclaw/skills/file-organization/`
- **隔离区**: `~/.quarantine/file-organization/`
- **配置文件**: `~/.openclaw/memory/file-organization-config.yaml`
- **主文档**: [README.md](README.md)

---

## ✨ 新增功能

### 功能: 快照 + Undo ⭐⭐⭐⭐⭐

**状态**: ✅ 已实现 (2026-04-07)

**实现文件**:
- `scripts/snapshot.py` - 快照管理模块
- `scripts/organizer.py` - 集成快照创建和恢复

**功能特性**:
- ✅ 整理前自动创建快照
- ✅ 快照包含文件原始路径、大小、哈希
- ✅ 支持 `python organizer.py --undo` 恢复
- ✅ 支持 `python organizer.py --list-snapshots` 列出快照
- ✅ 自动保留最近 10 个快照
- ✅ 预览模式 (`--dry-run`) 支持

**使用方法**:
```bash
# 列出所有快照
python organizer.py --list-snapshots

# 恢复最近的快照
python organizer.py ~/Desktop --undo

# 恢复特定快照
python organizer.py ~/Desktop --undo 20260407_103019

# 预览恢复（不实际执行）
python organizer.py ~/Desktop --undo --dry-run
```

**快照存储位置**:
```
~/.openclaw/memory/file-organization-snapshots/
├── 20260407_103019.json
├── 20260407_105432.json
└── ...
```

**已知限制**:
- ⚠️ 当前只能恢复隔离区的文件（.quarantine/）
- ⚠️ 被移动到其他目录的文件（Documents/, Pictures/ 等）需要增强查找逻辑
- 🔄 改进方案：在快照中记录文件的"目标位置"，恢复时优先查找目标位置

---

### 功能: Memory 用户偏好学习 ⭐⭐⭐⭐

**状态**: ✅ 已实现 (2026-04-07)

**实现文件**:
- `scripts/memory.py` - 偏好记忆管理模块
- `scripts/organizer.py` - 集成偏好学习和应用

**功能特性**:
- ✅ 自动记录文件放置位置
- ✅ 从文件名提取模式（扩展名、前缀、关键词）
- ✅ 学习用户偏好，生成个性化规则
- ✅ 置信度系统（使用次数越多，置信度越高）
- ✅ 支持 `--no-learn` 和 `--no-apply-prefs` 选项

**存储位置**:
```
~/.openclaw/memory/
├── file-organization-prefs.json      # 用户偏好规则
└── file-organization-history.jsonl   # 放置历史记录
```

**使用方法**:
```bash
# 查看偏好统计
python scripts/memory.py --stats

# 列出所有偏好规则
python scripts/memory.py --list-prefs

# 测试文件匹配
python scripts/memory.py --test-file "IMG_1234.jpg"

# 整理时不学习新偏好
python organizer.py ~/Desktop --no-learn

# 整理时不应用已有偏好
python organizer.py ~/Desktop --no-apply-prefs
```

**偏好规则示例**:
| 模式 | 类型 | 目标目录 | 置信度 | 使用次数 |
|------|------|----------|--------|----------|
| *.jpg | extension | /Pictures/Photos | 0.70 | 3 |
| ^([A-Z]{3})_\d+ | filename | /Pictures/Photos | 0.70 | 3 |
| *report* | glob | /Work/Reports | 0.50 | 1 |

---

## 📊 更新后的路线图

### 第一阶段（本周）- 安全感
- [x] Bug 1 & 2 修复（已完成 ✅）
- [x] 整理前快照 + 一键 Undo（已完成 ✅）
- [x] Memory 记录用户偏好（已完成 ✅）
- [x] 项目目录智能识别（已完成 ✅）

### 第二阶段（下周）- 懂用户
- [ ] 简单的配置文件
- [ ] 上下文感知整理
- [x] 日期格式自动转换（已完成 ✅）

---

*最后更新: 2026-04-07 22:00*
