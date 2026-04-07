#!/usr/bin/env python3
"""
智能分类器 - Categorizer

基于规则引擎智能分类文件，支持自定义分类规则。
"""

import os
import re
import yaml
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum


class ActionType(Enum):
    """操作类型"""
    MOVE = "move"          # 移动到目标目录
    COPY = "copy"          # 复制到目标目录
    DELETE = "delete"      # 删除
    QUARANTINE = "quarantine"  # 移入隔离区
    KEEP = "keep"          # 保持不动


@dataclass
class CategoryRule:
    """分类规则"""
    name: str
    extensions: List[str]
    patterns: List[str]
    dest_pattern: str
    action: ActionType = ActionType.MOVE
    organize_by_date: bool = False
    subtypes: Optional[Dict[str, str]] = None


class FileCategorizer:
    """文件智能分类器"""

    # 默认分类规则
    DEFAULT_RULES = {
        'images': {
            'name': '图片',
            'extensions': ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg',
                          '.bmp', '.heic', '.raw', '.tiff', '.ico'],
            'patterns': [
                r'screenshot', r'屏幕截图', r'IMG_\d+', r'DSC_\d+',
                r'微信图片', r'QQ图片', r'Picture\d+', r'Image\d+'
            ],
            'dest_pattern': 'Pictures/Organized/{date:YYYY-MM}/',
            'organize_by_date': True
        },
        'documents': {
            'name': '文档',
            'extensions': ['.pdf', '.doc', '.docx', '.txt', '.md', '.rtf',
                          '.xls', '.xlsx', '.ppt', '.pptx', '.csv', '.odt'],
            'patterns': [r'\.(pdf|doc|xls)', r'document', r'文档'],
            'dest_pattern': 'Documents/{subtype}/',
            'subtypes': {
                '.pdf': 'PDF',
                '.doc': 'Word',
                '.docx': 'Word',
                '.xls': 'Excel',
                '.xlsx': 'Excel',
                '.ppt': 'PowerPoint',
                '.pptx': 'PowerPoint',
                '.txt': 'Text',
                '.md': 'Markdown',
                '.csv': 'Data'
            }
        },
        'media_video': {
            'name': '视频',
            'extensions': ['.mp4', '.mov', '.avi', '.mkv', '.flv', '.wmv',
                          '.m4v', '.mpg', '.mpeg', '.3gp'],
            'patterns': [r'video', r'录像', r'录屏', r'录制'],
            'dest_pattern': 'Media/Video/{date:YYYY}/',
            'organize_by_date': True
        },
        'media_audio': {
            'name': '音频',
            'extensions': ['.mp3', '.flac', '.wav', '.m4a', '.ogg', '.wma', '.aac'],
            'patterns': [r'audio', r'recording', r'录音'],
            'dest_pattern': 'Media/Audio/'
        },
        'archives': {
            'name': '压缩包',
            'extensions': ['.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz'],
            'patterns': [r'\.zip$', r'\.rar$', r'\.7z$'],
            'dest_pattern': 'Archives/'
        },
        'installers': {
            'name': '安装包',
            'extensions': ['.exe', '.msi', '.dmg', '.pkg', '.deb', '.rpm', '.appx'],
            'patterns': [r'setup', r'installer', r'install', r'安装'],
            'dest_pattern': 'Archives/Installers/'
        },
        'code': {
            'name': '代码',
            'extensions': ['.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.cpp',
                          '.c', '.h', '.hpp', '.go', '.rs', '.php', '.rb'],
            'patterns': [r'\.py$', r'\.js$', r'script'],
            'dest_pattern': None,  # 代码文件不移动，保持原位置
            'action': 'keep'
        },
        'temp': {
            'name': '临时文件',
            'extensions': ['.tmp', '.temp', '.cache', '.bak', '.old', '.swp', '.swo'],
            'patterns': [
                r'^~\$', r'\.tmp$', r'\.temp$', r'\.cache$',
                r'^\.DS_Store$', r'^Thumbs\.db$', r'^desktop\.ini$',
                r'^\.localized$', r'^\._', r'\~$', r'^#.*#$'
            ],
            'dest_pattern': '.quarantine/temp/',
            'action': 'quarantine'
        }
    }

    # 保护目录列表
    PROTECTED_PATHS = [
        '.git', '.svn', '.hg', '.claude', '.openclaw',
        '.ssh', '.gnupg', 'node_modules', '.quarantine'
    ]

    def __init__(self, config_path: Optional[str] = None, base_dir: Optional[str] = None):
        """
        初始化分类器

        Args:
            config_path: 自定义规则配置文件路径
            base_dir: 基础目录（用于解析相对路径）
        """
        self.base_dir = Path(base_dir) if base_dir else Path.home()
        self.rules = self._load_rules(config_path)
        self.operations: List[Dict] = []

    def _load_rules(self, config_path: Optional[str]) -> Dict[str, CategoryRule]:
        """加载分类规则"""
        rules = {}

        # 从配置文件加载（如果存在）
        if config_path and Path(config_path).exists():
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
                if config and 'categories' in config:
                    for key, data in config['categories'].items():
                        rules[key] = self._create_rule(key, data)

        # 如果没有加载到规则，使用默认规则
        if not rules:
            for key, data in self.DEFAULT_RULES.items():
                rules[key] = self._create_rule(key, data)

        return rules

    def _create_rule(self, key: str, data: Dict) -> CategoryRule:
        """从字典创建规则对象"""
        action_str = data.get('action', 'move')
        action = ActionType(action_str) if action_str in [a.value for a in ActionType] else ActionType.MOVE

        return CategoryRule(
            name=data.get('name', key),
            extensions=[e.lower() if e.startswith('.') else f'.{e.lower()}'
                       for e in data.get('extensions', [])],
            patterns=data.get('patterns', []),
            dest_pattern=data.get('dest_pattern', ''),
            action=action,
            organize_by_date=data.get('organize_by_date', False),
            subtypes=data.get('subtypes')
        )

    def _match_extension(self, filename: str, extensions: List[str]) -> bool:
        """匹配文件扩展名"""
        name_lower = filename.lower()
        return any(name_lower.endswith(ext) for ext in extensions)

    def _match_pattern(self, filename: str, patterns: List[str]) -> bool:
        """匹配文件名模式"""
        for pattern in patterns:
            try:
                if re.search(pattern, filename, re.IGNORECASE):
                    return True
            except re.error:
                continue
        return False

    def _is_protected_path(self, path: str) -> bool:
        """检查路径是否受保护"""
        path_lower = path.lower()
        return any(protected in path_lower for protected in self.PROTECTED_PATHS)

    def _resolve_destination(self, rule: CategoryRule, file_info: Dict) -> Optional[Path]:
        """
        解析目标路径（返回完整文件路径：目录 + 文件名）

        Args:
            rule: 分类规则
            file_info: 文件信息字典

        Returns:
            完整目标文件路径或 None
        """
        if not rule.dest_pattern:
            return None

        # 获取原文件名
        filename = file_info.get('name', '')
        if not filename:
            return None

        # 处理子类型
        dest = rule.dest_pattern
        if rule.subtypes:
            ext = file_info.get('extension', '').lower()
            subtype = rule.subtypes.get(ext, 'Other')
            dest = dest.replace('{subtype}', subtype)

        # 处理日期变量（支持人类可读格式自动转换）
        if '{date:' in dest:
            modified_time = file_info.get('modified_time', datetime.now().timestamp())
            dt = datetime.fromtimestamp(modified_time)

            # 解析日期格式
            import re
            date_matches = re.findall(r'\{date:([^}]+)\}', dest)
            for fmt in date_matches:
                # 转换人类可读格式为 strftime 格式码
                py_fmt = self._convert_date_format(fmt)
                formatted = dt.strftime(py_fmt)
                dest = dest.replace(f'{{date:{fmt}}}', formatted)

        # 组合完整路径（目录 + 文件名）
        target_dir = self.base_dir / dest
        target_path = target_dir / filename
        return target_path.resolve()

    def _convert_date_format(self, fmt: str) -> str:
        """
        将人类可读的日期格式转换为 Python strftime 格式码

        支持格式:
        - YYYY -> %Y (2026)
        - MM -> %m (04)
        - DD -> %d (06)
        - HH -> %H (14)
        - mm -> %M (30)
        - ss -> %S (45)

        Args:
            fmt: 人类可读格式，如 "YYYY-MM"

        Returns:
            strftime 格式码，如 "%Y-%m"
        """
        format_map = {
            'YYYY': '%Y',
            'MM': '%m',
            'DD': '%d',
            'HH': '%H',
            'mm': '%M',
            'ss': '%S',
        }

        result = fmt
        for human, code in format_map.items():
            result = result.replace(human, code)

        return result

    def categorize(self, file_info: Dict) -> Tuple[Optional[str], Optional[Path], ActionType]:
        """
        对单个文件进行分类

        Args:
            file_info: 文件信息字典，包含 name, extension, path, modified_time 等

        Returns:
            (分类名, 目标路径, 操作类型)
        """
        filename = file_info.get('name', '')
        filepath = file_info.get('path', '')

        # 检查是否为保护路径
        if self._is_protected_path(filepath):
            return ('protected', None, ActionType.KEEP)

        # 按优先级匹配规则
        for category, rule in self.rules.items():
            is_match = False

            # 检查扩展名
            if self._match_extension(filename, rule.extensions):
                is_match = True

            # 检查文件名模式
            if not is_match and self._match_pattern(filename, rule.patterns):
                is_match = True

            if is_match:
                # 解析目标路径
                dest = self._resolve_destination(rule, file_info)
                return (category, dest, rule.action)

        # 没有匹配的规则
        return ('other', None, ActionType.KEEP)

    def categorize_batch(self, files_info: List[Dict]) -> List[Dict]:
        """
        批量分类文件

        Args:
            files_info: 文件信息列表

        Returns:
            添加了分类信息的文件列表
        """
        results = []

        for file_info in files_info:
            category, dest, action = self.categorize(file_info)

            result = file_info.copy()
            result.update({
                'category': category,
                'target_path': str(dest) if dest else None,
                'action': action.value
            })
            results.append(result)

        return results

    def generate_operation_plan(self, categorized_files: List[Dict]) -> Dict:
        """
        生成操作计划

        Args:
            categorized_files: 已分类的文件列表

        Returns:
            操作计划字典
        """
        operations = {
            'move': [],
            'copy': [],
            'delete': [],
            'quarantine': [],
            'keep': []
        }

        stats = {
            'total': len(categorized_files),
            'by_category': {},
            'space_to_reclaim': 0
        }

        for file_info in categorized_files:
            action = file_info.get('action', 'keep')
            category = file_info.get('category', 'other')

            # 统计分类
            stats['by_category'][category] = stats['by_category'].get(category, 0) + 1

            # 添加到操作列表
            if action in operations:
                operations[action].append({
                    'source': file_info.get('path'),
                    'target': file_info.get('target_path'),
                    'size': file_info.get('size', 0),
                    'reason': f"分类: {category}"
                })

                # 统计可释放空间
                if action in ['delete', 'quarantine']:
                    stats['space_to_reclaim'] += file_info.get('size', 0)

        return {
            'operations': operations,
            'stats': stats,
            'summary': self._generate_summary(operations, stats)
        }

    def _generate_summary(self, operations: Dict, stats: Dict) -> str:
        """生成人类可读的操作摘要"""
        lines = ["📁 文件整理计划", "=" * 40]

        # 分类统计
        lines.append("\n📊 分类统计:")
        for cat, count in sorted(stats['by_category'].items()):
            lines.append(f"  {cat}: {count} 个文件")

        # 操作概览
        lines.append("\n🎯 操作概览:")
        if operations['move']:
            lines.append(f"  📦 移动: {len(operations['move'])} 个文件")
        if operations['delete']:
            lines.append(f"  🗑️  删除: {len(operations['delete'])} 个文件")
        if operations['quarantine']:
            lines.append(f"  🛡️  隔离: {len(operations['quarantine'])} 个文件")
        if operations['keep']:
            lines.append(f"  ✅ 保留: {len(operations['keep'])} 个文件")

        # 空间释放
        size = stats['space_to_reclaim']
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                lines.append(f"\n💾 预计释放空间: {size:.1f} {unit}")
                break
            size /= 1024

        return '\n'.join(lines)

    def export_config(self, output_path: str):
        """导出当前配置"""
        config = {
            'categories': {}
        }

        for key, rule in self.rules.items():
            config['categories'][key] = {
                'name': rule.name,
                'extensions': rule.extensions,
                'patterns': rule.patterns,
                'dest_pattern': rule.dest_pattern,
                'action': rule.action.value,
                'organize_by_date': rule.organize_by_date,
                'subtypes': rule.subtypes
            }

        with open(output_path, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False)


def main():
    """命令行入口"""
    import argparse
    import json

    parser = argparse.ArgumentParser(description='文件智能分类器')
    parser.add_argument('input', help='输入文件（scanner 生成的 JSON）')
    parser.add_argument('-c', '--config', help='自定义规则配置文件')
    parser.add_argument('-o', '--output', help='输出 JSON 文件路径')
    parser.add_argument('--base-dir', help='基础目录（默认: 用户主目录）')
    parser.add_argument('--export-config', help='导出默认配置到指定路径')

    args = parser.parse_args()

    # 导出默认配置
    if args.export_config:
        cat = FileCategorizer()
        cat.export_config(args.export_config)
        print(f"配置已导出到: {args.export_config}")
        return 0

    # 读取扫描结果
    with open(args.input, 'r', encoding='utf-8') as f:
        data = json.load(f)

    files = data.get('files', [])

    # 创建分类器
    categorizer = FileCategorizer(
        config_path=args.config,
        base_dir=args.base_dir
    )

    # 分类
    print("正在分类文件...")
    categorized = categorizer.categorize_batch(files)

    # 生成操作计划
    plan = categorizer.generate_operation_plan(categorized)

    # 显示摘要
    print("\n" + plan['summary'])

    # 保存结果
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump({
                'files': categorized,
                'plan': plan
            }, f, ensure_ascii=False, indent=2)
        print(f"\n结果已保存到: {args.output}")

    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
