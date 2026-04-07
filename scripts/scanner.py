#!/usr/bin/env python3
"""
文件扫描分析器 - File Scanner

递归扫描目录，收集文件元数据，识别重复文件，生成文件热度统计。
"""

import os
import sys
import json
import hashlib
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import List, Dict, Set, Optional, Iterator
from collections import defaultdict
import argparse


@dataclass
class FileInfo:
    """文件信息数据类"""
    path: str
    name: str
    extension: str
    size: int
    modified_time: float
    created_time: float
    hash: Optional[str] = None
    category: Optional[str] = None
    is_duplicate: bool = False
    is_temp: bool = False
    is_cache: bool = False
    access_count: int = 0

    def to_dict(self) -> dict:
        """转换为字典"""
        return asdict(self)

    @property
    def size_human(self) -> str:
        """人类可读的文件大小"""
        size = self.size
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} PB"

    @property
    def modified_datetime(self) -> datetime:
        """修改时间转 datetime"""
        return datetime.fromtimestamp(self.modified_time)

    @property
    def age_days(self) -> int:
        """文件存在天数"""
        return (datetime.now() - self.modified_datetime).days


class FileScanner:
    """文件扫描器"""

    # 临时文件模式
    TEMP_PATTERNS = [
        '~$', '.tmp', '.temp', '.cache', '.bak', '.old', '.swp',
        '.DS_Store', 'Thumbs.db', 'desktop.ini', '.localized',
        '._*', '*~', '#*#'
    ]

    # 缓存目录模式
    CACHE_PATTERNS = [
        '__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache',
        'node_modules/.cache', '.npm', '.yarn', '.pnpm-store',
        '.gradle', '.m2', '.ivy2', '.sbt',
        'target/streams', 'build/tmp'
    ]

    # 保护目录（永不扫描）
    PROTECTED_PATTERNS = [
        '.git', '.svn', '.hg',  # 版本控制
        '.claude', '.openclaw',  # AI 工具配置
        '.ssh', '.gnupg',  # 敏感配置
        '.quarantine',  # 本 skill 的隔离区
    ]

    def __init__(
        self,
        target_path: str,
        min_size: int = 0,
        max_size: Optional[int] = None,
        follow_symlinks: bool = False,
        include_hidden: bool = True  # ⭐ 修改为 True，确保能扫描到 .DS_Store 等缓存文件
    ):
        self.target_path = Path(target_path).resolve()
        self.min_size = min_size
        self.max_size = max_size
        self.follow_symlinks = follow_symlinks
        self.include_hidden = include_hidden

        self.files: List[FileInfo] = []
        self.errors: List[str] = []
        self._hash_cache: Dict[str, str] = {}

    def _is_protected(self, path: Path) -> bool:
        """检查路径是否受保护"""
        for part in path.parts:
            for pattern in self.PROTECTED_PATTERNS:
                if pattern in part:
                    return True
        return False

    def _is_temp_file(self, filename: str) -> bool:
        """判断是否为临时文件或缓存文件"""
        import fnmatch

        name_lower = filename.lower()

        for pattern in self.TEMP_PATTERNS:
            pattern_lower = pattern.lower()

            # 处理通配符模式
            if '*' in pattern:
                if fnmatch.fnmatch(name_lower, pattern_lower):
                    return True
            # 完全匹配（如 .DS_Store）
            elif name_lower == pattern_lower:
                return True
            # 后缀匹配（如 .tmp）
            elif pattern.startswith('.') and name_lower.endswith(pattern_lower):
                return True
            # 包含匹配
            elif pattern_lower in name_lower:
                return True

        return False

    def _is_cache_dir(self, path: Path) -> bool:
        """判断是否为缓存目录"""
        path_str = str(path).lower()
        for pattern in self.CACHE_PATTERNS:
            if pattern.lower() in path_str:
                return True
        return False

    def _calculate_hash(self, filepath: Path, chunk_size: int = 8192) -> Optional[str]:
        """计算文件 SHA256 哈希（用于重复检测）"""
        try:
            sha256 = hashlib.sha256()
            with open(filepath, 'rb') as f:
                while chunk := f.read(chunk_size):
                    sha256.update(chunk)
            return sha256.hexdigest()
        except (IOError, OSError) as e:
            self.errors.append(f"无法读取文件 {filepath}: {e}")
            return None

    def _scan_file(self, filepath: Path) -> Optional[FileInfo]:
        """扫描单个文件"""
        try:
            stat = filepath.stat()

            # 大小过滤
            size = stat.st_size
            if size < self.min_size:
                return None
            if self.max_size and size > self.max_size:
                return None

            # 获取文件信息
            info = FileInfo(
                path=str(filepath),
                name=filepath.name,
                extension=filepath.suffix.lower(),
                size=size,
                modified_time=stat.st_mtime,
                created_time=stat.st_ctime,
                is_temp=self._is_temp_file(filepath.name),
                is_cache=self._is_cache_dir(filepath.parent)
            )

            return info

        except (IOError, OSError, PermissionError) as e:
            self.errors.append(f"无法访问 {filepath}: {e}")
            return None

    def scan(self, progress_callback=None) -> List[FileInfo]:
        """
        执行扫描

        Args:
            progress_callback: 进度回调函数，接收 (当前数量, 当前路径)

        Returns:
            文件信息列表
        """
        self.files = []
        self.errors = []

        if not self.target_path.exists():
            raise FileNotFoundError(f"目标路径不存在: {self.target_path}")

        count = 0

        for root, dirs, files in os.walk(self.target_path, followlinks=self.follow_symlinks):
            root_path = Path(root)

            # 过滤隐藏目录
            if not self.include_hidden:
                dirs[:] = [d for d in dirs if not d.startswith('.')]

            # 过滤受保护目录
            dirs[:] = [d for d in dirs if not self._is_protected(root_path / d)]

            for filename in files:
                # 跳过隐藏文件
                if not self.include_hidden and filename.startswith('.'):
                    continue

                filepath = root_path / filename

                # 检查是否为受保护路径
                if self._is_protected(filepath):
                    continue

                # 扫描文件
                info = self._scan_file(filepath)
                if info:
                    self.files.append(info)
                    count += 1

                    if progress_callback and count % 10 == 0:
                        progress_callback(count, str(filepath))

        # 按修改时间排序（最新的在前）
        self.files.sort(key=lambda x: x.modified_time, reverse=True)

        return self.files

    def find_duplicates(self) -> Dict[str, List[FileInfo]]:
        """
        查找重复文件

        Returns:
            哈希值 -> 文件列表 的映射
        """
        duplicates: Dict[str, List[FileInfo]] = defaultdict(list)

        # 按大小分组（相同大小才可能是重复）
        size_groups: Dict[int, List[FileInfo]] = defaultdict(list)
        for info in self.files:
            size_groups[info.size].append(info)

        # 对相同大小的文件计算哈希
        for size, files in size_groups.items():
            if len(files) < 2:
                continue

            for info in files:
                file_hash = self._calculate_hash(Path(info.path))
                if file_hash:
                    info.hash = file_hash
                    duplicates[file_hash].append(info)

        # 过滤出真正的重复项（2个及以上）
        return {h: files for h, files in duplicates.items() if len(files) >= 2}

    def get_category_stats(self) -> Dict[str, Dict]:
        """
        获取分类统计

        Returns:
            分类统计信息
        """
        stats = defaultdict(lambda: {'count': 0, 'size': 0})

        extension_map = {
            # 图片
            '.jpg': 'images', '.jpeg': 'images', '.png': 'images',
            '.gif': 'images', '.webp': 'images', '.svg': 'images',
            '.bmp': 'images', '.heic': 'images', '.raw': 'images',
            # 文档
            '.pdf': 'documents', '.doc': 'documents', '.docx': 'documents',
            '.txt': 'documents', '.md': 'documents', '.xls': 'documents',
            '.xlsx': 'documents', '.ppt': 'documents', '.pptx': 'documents',
            '.csv': 'documents',
            # 媒体
            '.mp4': 'media', '.mov': 'media', '.avi': 'media',
            '.mkv': 'media', '.mp3': 'audio', '.flac': 'audio',
            '.wav': 'audio', '.m4a': 'audio',
            # 代码
            '.py': 'code', '.js': 'code', '.ts': 'code',
            '.java': 'code', '.cpp': 'code', '.c': 'code',
            '.go': 'code', '.rs': 'code', '.html': 'code', '.css': 'code',
            # 压缩包
            '.zip': 'archive', '.rar': 'archive', '.7z': 'archive',
            '.tar': 'archive', '.gz': 'archive',
            # 安装包
            '.exe': 'installer', '.msi': 'installer', '.dmg': 'installer',
        }

        for info in self.files:
            category = 'other'

            # 检查是否为临时文件
            if info.is_temp or info.is_cache:
                category = 'temp'
            else:
                category = extension_map.get(info.extension, 'other')

            info.category = category
            stats[category]['count'] += 1
            stats[category]['size'] += info.size

        # 转换为人类可读的大小
        for cat, data in stats.items():
            size = data['size']
            for unit in ['B', 'KB', 'MB', 'GB']:
                if size < 1024:
                    data['size_human'] = f"{size:.1f} {unit}"
                    break
                size /= 1024
            else:
                data['size_human'] = f"{size:.1f} TB"

        return dict(stats)

    def get_summary(self) -> dict:
        """获取扫描摘要"""
        total_size = sum(f.size for f in self.files)

        # 人类可读的总大小
        size = total_size
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                size_human = f"{size:.1f} {unit}"
                break
            size /= 1024
        else:
            size_human = f"{size:.1f} PB"

        # 查找重复文件
        duplicates = self.find_duplicates()
        duplicate_count = sum(len(files) - 1 for files in duplicates.values())
        duplicate_size = sum(
            sum(f.size for f in files[1:])  # 保留一份，其余算可节省空间
            for files in duplicates.values()
        )

        # 统计临时文件
        temp_files = [f for f in self.files if f.is_temp or f.is_cache]
        temp_size = sum(f.size for f in temp_files)

        return {
            'total_files': len(self.files),
            'total_size': total_size,
            'total_size_human': size_human,
            'categories': self.get_category_stats(),
            'duplicates': {
                'count': duplicate_count,
                'groups': len(duplicates),
                'wasted_space': duplicate_size
            },
            'temp_files': {
                'count': len(temp_files),
                'size': temp_size
            },
            'errors': len(self.errors)
        }

    def export_json(self, output_path: Optional[str] = None) -> str:
        """导出扫描结果为 JSON"""
        data = {
            'scan_info': {
                'target': str(self.target_path),
                'scan_time': datetime.now().isoformat(),
                'options': {
                    'min_size': self.min_size,
                    'max_size': self.max_size,
                    'include_hidden': self.include_hidden
                }
            },
            'summary': self.get_summary(),
            'files': [f.to_dict() for f in self.files],
            'errors': self.errors
        }

        json_str = json.dumps(data, ensure_ascii=False, indent=2)

        if output_path:
            Path(output_path).write_text(json_str, encoding='utf-8')

        return json_str


def main():
    parser = argparse.ArgumentParser(description='文件扫描分析器')
    parser.add_argument('target', help='要扫描的目标目录')
    parser.add_argument('-o', '--output', help='输出 JSON 文件路径')
    parser.add_argument('--min-size', type=int, default=0, help='最小文件大小（字节）')
    parser.add_argument('--max-size', type=int, help='最大文件大小（字节）')
    parser.add_argument('--include-hidden', action='store_true', help='包含隐藏文件')
    parser.add_argument('--find-duplicates', action='store_true', help='查找重复文件')

    args = parser.parse_args()

    def progress(count, path):
        print(f"\r已扫描 {count} 个文件...", end='', flush=True)

    scanner = FileScanner(
        target_path=args.target,
        min_size=args.min_size,
        max_size=args.max_size,
        include_hidden=args.include_hidden
    )

    print(f"开始扫描: {args.target}")
    scanner.scan(progress_callback=progress)
    print(f"\n扫描完成，共 {len(scanner.files)} 个文件")

    # 查找重复文件
    if args.find_duplicates:
        print("正在查找重复文件...")
        duplicates = scanner.find_duplicates()
        print(f"发现 {len(duplicates)} 组重复文件")

    # 输出摘要
    summary = scanner.get_summary()
    print(f"\n扫描摘要:")
    print(f"  总文件数: {summary['total_files']}")
    print(f"  总大小: {summary['total_size_human']}")
    print(f"  重复文件: {summary['duplicates']['count']} 个")
    print(f"  临时文件: {summary['temp_files']['count']} 个")

    # 分类统计
    print(f"\n分类统计:")
    for cat, data in summary['categories'].items():
        print(f"  {cat}: {data['count']} 个, {data['size_human']}")

    # 导出 JSON
    if args.output:
        scanner.export_json(args.output)
        print(f"\n结果已保存到: {args.output}")

    return 0


if __name__ == '__main__':
    sys.exit(main())
