#!/usr/bin/env python3
"""
Memory 用户偏好学习模块

记录用户的文件放置偏好，学习用户的整理习惯，实现个性化推荐。
"""

import os
import json
import re
import fnmatch
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple, Set
from dataclasses import dataclass, asdict, field
from collections import defaultdict
import hashlib


@dataclass
class UserPreference:
    """用户偏好规则"""
    pattern: str              # 匹配模式（文件名或扩展名）
    pattern_type: str         # 'extension', 'filename', 'glob', 'regex'
    target_dir: str           # 目标目录
    action: str               # 'move', 'copy', 'keep'
    confidence: float         # 置信度（0.0-1.0）
    usage_count: int          # 使用次数
    last_used: str            # ISO 格式时间
    examples: List[str] = field(default_factory=list)  # 示例文件

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'UserPreference':
        return cls(**data)


@dataclass
class ExclusionRule:
    """排除规则"""
    pattern: str              # 匹配模式
    pattern_type: str         # 'path', 'extension', 'filename'
    reason: str               # 排除原因
    created_at: str           # 创建时间

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'ExclusionRule':
        return cls(**data)


@dataclass
class FilePlacementRecord:
    """文件放置记录"""
    filename: str
    source_dir: str
    target_dir: str
    category: str
    timestamp: str
    file_hash: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


class PreferenceMemory:
    """用户偏好记忆管理器"""

    # 默认存储路径
    DEFAULT_MEMORY_DIR = Path.home() / '.openclaw' / 'memory'
    PREFS_FILE = 'file-organization-prefs.json'
    HISTORY_FILE = 'file-organization-history.jsonl'

    # 置信度阈值
    CONFIDENCE_THRESHOLD = 0.6
    MIN_USAGE_COUNT = 2

    def __init__(self, memory_dir: Optional[str] = None):
        """
        初始化偏好记忆管理器

        Args:
            memory_dir: 记忆存储目录，默认 ~/.openclaw/memory/
        """
        if memory_dir:
            self.memory_dir = Path(memory_dir).expanduser()
        else:
            self.memory_dir = self.DEFAULT_MEMORY_DIR

        self.prefs_file = self.memory_dir / self.PREFS_FILE
        self.history_file = self.memory_dir / self.HISTORY_FILE

        # 数据
        self.preferences: List[UserPreference] = []
        self.exclusions: List[ExclusionRule] = []
        self.placement_history: List[FilePlacementRecord] = []

        self._ensure_dir()
        self._load()

    def _ensure_dir(self):
        """确保目录存在"""
        self.memory_dir.mkdir(parents=True, exist_ok=True)

    def _load(self):
        """从文件加载偏好数据"""
        # 加载偏好规则
        if self.prefs_file.exists():
            try:
                with open(self.prefs_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.preferences = [
                        UserPreference.from_dict(p)
                        for p in data.get('preferences', [])
                    ]
                    self.exclusions = [
                        ExclusionRule.from_dict(e)
                        for e in data.get('exclusions', [])
                    ]
            except Exception as e:
                print(f"警告: 无法加载偏好文件: {e}", file=os.sys.stderr)

        # 加载历史记录（只加载最近 1000 条）
        if self.history_file.exists():
            try:
                with open(self.history_file, 'r', encoding='utf-8') as f:
                    lines = f.readlines()[-1000:]  # 只保留最近 1000 条
                    for line in lines:
                        line = line.strip()
                        if line:
                            record = json.loads(line)
                            self.placement_history.append(
                                FilePlacementRecord(**record)
                            )
            except Exception as e:
                print(f"警告: 无法加载历史文件: {e}", file=os.sys.stderr)

    def _save(self):
        """保存偏好数据到文件"""
        # 保存偏好规则
        data = {
            'version': '1.0',
            'updated_at': datetime.now().isoformat(),
            'preferences': [p.to_dict() for p in self.preferences],
            'exclusions': [e.to_dict() for e in self.exclusions],
            'stats': {
                'total_preferences': len(self.preferences),
                'total_exclusions': len(self.exclusions),
                'total_history': len(self.placement_history)
            }
        }

        with open(self.prefs_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def record_placement(
        self,
        filename: str,
        source_dir: str,
        target_dir: str,
        category: str,
        file_hash: Optional[str] = None
    ):
        """
        记录文件放置位置

        Args:
            filename: 文件名
            source_dir: 源目录
            target_dir: 目标目录
            category: 文件分类
            file_hash: 文件哈希（可选）
        """
        record = FilePlacementRecord(
            filename=filename,
            source_dir=source_dir,
            target_dir=target_dir,
            category=category,
            timestamp=datetime.now().isoformat(),
            file_hash=file_hash
        )

        # 添加到内存
        self.placement_history.append(record)

        # 追加到文件
        with open(self.history_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record.to_dict(), ensure_ascii=False) + '\n')

        # 更新或创建偏好规则
        self._update_preference(filename, target_dir, category)

    def _update_preference(self, filename: str, target_dir: str, category: str):
        """根据新的放置记录更新偏好规则"""
        # 提取模式
        patterns = self._extract_patterns(filename)

        for pattern, pattern_type in patterns:
            # 查找现有偏好
            existing = None
            for pref in self.preferences:
                if pref.pattern == pattern and pref.target_dir == target_dir:
                    existing = pref
                    break

            if existing:
                # 更新现有偏好
                existing.usage_count += 1
                existing.last_used = datetime.now().isoformat()
                # 增加置信度
                existing.confidence = min(1.0, existing.confidence + 0.1)
                if filename not in existing.examples:
                    existing.examples.append(filename)
                    if len(existing.examples) > 5:  # 只保留 5 个示例
                        existing.examples.pop(0)
            else:
                # 创建新偏好
                new_pref = UserPreference(
                    pattern=pattern,
                    pattern_type=pattern_type,
                    target_dir=target_dir,
                    action='move',
                    confidence=0.5,  # 初始置信度
                    usage_count=1,
                    last_used=datetime.now().isoformat(),
                    examples=[filename]
                )
                self.preferences.append(new_pref)

        # 保存到文件
        self._save()

    def _extract_patterns(self, filename: str) -> List[Tuple[str, str]]:
        """从文件名提取匹配模式"""
        patterns = []

        # 1. 扩展名模式
        if '.' in filename:
            ext = Path(filename).suffix.lower()
            if ext:
                patterns.append((f"*{ext}", "extension"))

        # 2. 文件名前缀模式（如 IMG_, Screenshot, 2024-）
        # 匹配常见的前缀模式
        prefix_patterns = [
            (r'^(IMG|DSC|VID)_\d+', r'^([A-Z]{3})_\d+'),  # 相机文件名
            (r'^Screenshot', r'^Screenshot'),              # 截图
            (r'^\d{4}[-_]', r'^\d{4}[-_]'),               # 日期前缀
            (r'^(report|summary|周报)', r'^(report|summary|周报)'),  # 报告
        ]

        for regex, pattern in prefix_patterns:
            if re.match(regex, filename, re.IGNORECASE):
                patterns.append((pattern, "filename"))

        # 3. 包含特定关键词
        keywords = ['report', 'summary', 'meeting', 'invoice', 'contract', '合同', '报告', '发票']
        for kw in keywords:
            if kw.lower() in filename.lower():
                patterns.append((f"*{kw}*", "glob"))

        return patterns

    def get_preference(self, filename: str, source_dir: str) -> Optional[UserPreference]:
        """
        获取文件的推荐偏好

        Args:
            filename: 文件名
            source_dir: 源目录

        Returns:
            最佳匹配的偏好规则，如果没有则返回 None
        """
        # 首先检查排除规则
        if self._is_excluded(filename, source_dir):
            return None

        # 查找匹配的偏好
        matches = []
        for pref in self.preferences:
            if self._match_pattern(filename, pref.pattern, pref.pattern_type):
                matches.append(pref)

        if not matches:
            return None

        # 按置信度和使用次数排序
        matches.sort(key=lambda p: (p.confidence, p.usage_count), reverse=True)
        best_match = matches[0]

        # 检查置信度是否足够高
        if best_match.confidence < self.CONFIDENCE_THRESHOLD:
            return None
        if best_match.usage_count < self.MIN_USAGE_COUNT:
            return None

        return best_match

    def _match_pattern(self, filename: str, pattern: str, pattern_type: str) -> bool:
        """检查文件名是否匹配模式"""
        if pattern_type == 'extension':
            return filename.lower().endswith(pattern.lower().lstrip('*'))
        elif pattern_type == 'filename':
            return re.match(pattern, filename, re.IGNORECASE) is not None
        elif pattern_type == 'glob':
            return fnmatch.fnmatch(filename, pattern)
        elif pattern_type == 'regex':
            return re.search(pattern, filename, re.IGNORECASE) is not None
        return False

    def add_exclusion(
        self,
        pattern: str,
        pattern_type: str = 'path',
        reason: str = ""
    ):
        """
        添加排除规则

        Args:
            pattern: 匹配模式
            pattern_type: 'path', 'extension', 'filename'
            reason: 排除原因
        """
        # 检查是否已存在
        for ex in self.exclusions:
            if ex.pattern == pattern and ex.pattern_type == pattern_type:
                return

        exclusion = ExclusionRule(
            pattern=pattern,
            pattern_type=pattern_type,
            reason=reason or "用户排除",
            created_at=datetime.now().isoformat()
        )
        self.exclusions.append(exclusion)
        self._save()

    def _is_excluded(self, filename: str, source_dir: str) -> bool:
        """检查文件是否被排除"""
        for ex in self.exclusions:
            if ex.pattern_type == 'path':
                if ex.pattern in source_dir:
                    return True
            elif ex.pattern_type == 'extension':
                if filename.endswith(ex.pattern):
                    return True
            elif ex.pattern_type == 'filename':
                if fnmatch.fnmatch(filename, ex.pattern):
                    return True
        return False

    def get_similar_files(self, filename: str, limit: int = 5) -> List[FilePlacementRecord]:
        """
        查找历史记录中相似的文件

        Args:
            filename: 文件名
            limit: 返回数量限制

        Returns:
            相似的文件记录列表
        """
        similar = []

        # 按扩展名匹配
        ext = Path(filename).suffix.lower()

        for record in reversed(self.placement_history):  # 最近的优先
            if record.filename.lower().endswith(ext):
                similar.append(record)
                if len(similar) >= limit:
                    break

        return similar

    def get_stats(self) -> Dict:
        """获取偏好统计信息"""
        return {
            'total_preferences': len(self.preferences),
            'total_exclusions': len(self.exclusions),
            'total_history': len(self.placement_history),
            'high_confidence_prefs': len([p for p in self.preferences if p.confidence >= 0.8]),
            'recent_7_days': len([
                p for p in self.preferences
                if (datetime.now() - datetime.fromisoformat(p.last_used)).days <= 7
            ])
        }

    def export_preferences(self, output_path: str):
        """导出偏好配置"""
        data = {
            'version': '1.0',
            'exported_at': datetime.now().isoformat(),
            'preferences': [p.to_dict() for p in self.preferences],
            'exclusions': [e.to_dict() for e in self.exclusions]
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def import_preferences(self, input_path: str):
        """导入偏好配置"""
        with open(input_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 合并偏好（避免重复）
        imported_prefs = [UserPreference.from_dict(p) for p in data.get('preferences', [])]
        for new_pref in imported_prefs:
            exists = False
            for existing in self.preferences:
                if existing.pattern == new_pref.pattern and existing.target_dir == new_pref.target_dir:
                    exists = True
                    # 更新置信度
                    existing.confidence = max(existing.confidence, new_pref.confidence)
                    existing.usage_count += new_pref.usage_count
                    break
            if not exists:
                self.preferences.append(new_pref)

        # 合并排除规则
        imported_exclusions = [ExclusionRule.from_dict(e) for e in data.get('exclusions', [])]
        for new_ex in imported_exclusions:
            if not any(e.pattern == new_ex.pattern for e in self.exclusions):
                self.exclusions.append(new_ex)

        self._save()

    def reset(self):
        """重置所有偏好数据"""
        self.preferences = []
        self.exclusions = []
        self.placement_history = []

        # 删除文件
        if self.prefs_file.exists():
            self.prefs_file.unlink()
        if self.history_file.exists():
            self.history_file.unlink()


def main():
    """命令行入口"""
    import argparse

    parser = argparse.ArgumentParser(description='Memory 用户偏好管理')
    parser.add_argument('--stats', action='store_true', help='显示偏好统计')
    parser.add_argument('--list-prefs', action='store_true', help='列出所有偏好规则')
    parser.add_argument('--list-exclusions', action='store_true', help='列出所有排除规则')
    parser.add_argument('--export', metavar='PATH', help='导出偏好到文件')
    parser.add_argument('--import-file', metavar='PATH', help='从文件导入偏好')
    parser.add_argument('--reset', action='store_true', help='重置所有偏好数据')
    parser.add_argument('--test-file', metavar='FILENAME', help='测试文件匹配哪些偏好')

    args = parser.parse_args()

    memory = PreferenceMemory()

    if args.stats:
        stats = memory.get_stats()
        print("📊 偏好统计:")
        for key, value in stats.items():
            print(f"  {key}: {value}")

    elif args.list_prefs:
        if not memory.preferences:
            print("暂无偏好规则")
            return 0

        print(f"{'模式':<20} {'目标目录':<30} {'置信度':<8} {'使用次数':<8} {'最后使用'}")
        print("=" * 100)
        for pref in sorted(memory.preferences, key=lambda p: p.confidence, reverse=True):
            time_str = pref.last_used[:10]
            print(f"{pref.pattern:<20} {pref.target_dir:<30} "
                  f"{pref.confidence:<8.2f} {pref.usage_count:<8} {time_str}")

    elif args.list_exclusions:
        if not memory.exclusions:
            print("暂无排除规则")
            return 0

        print(f"{'模式':<20} {'类型':<10} {'原因':<20}")
        print("=" * 60)
        for ex in memory.exclusions:
            print(f"{ex.pattern:<20} {ex.pattern_type:<10} {ex.reason:<20}")

    elif args.export:
        memory.export_preferences(args.export)
        print(f"偏好已导出到: {args.export}")

    elif args.import_file:
        memory.import_preferences(args.import_file)
        print(f"偏好已从 {args.import_file} 导入")

    elif args.reset:
        confirm = input("确定要重置所有偏好数据吗？此操作不可恢复 (yes/no): ")
        if confirm.lower() == 'yes':
            memory.reset()
            print("偏好数据已重置")
        else:
            print("操作已取消")

    elif args.test_file:
        pref = memory.get_preference(args.test_file, "/tmp/test")
        if pref:
            print(f"✅ 找到匹配偏好:")
            print(f"  模式: {pref.pattern}")
            print(f"  目标: {pref.target_dir}")
            print(f"  置信度: {pref.confidence:.2f}")
            print(f"  使用次数: {pref.usage_count}")
        else:
            print("❌ 未找到匹配偏好")

        # 显示相似文件
        similar = memory.get_similar_files(args.test_file)
        if similar:
            print(f"\n相似文件历史 ({len(similar)} 个):")
            for rec in similar[:3]:
                print(f"  - {rec.filename} → {rec.target_dir}")

    else:
        parser.print_help()

    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
