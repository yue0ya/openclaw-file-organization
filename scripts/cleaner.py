#!/usr/bin/env python3
"""
文件清理器 - Cleaner

安全清理临时文件、缓存、重复文件等。
"""

import os
import shutil
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Callable
from dataclasses import dataclass
from enum import Enum
import gzip


class CleanupResult(Enum):
    """清理结果"""
    SUCCESS = "success"
    SKIPPED = "skipped"
    FAILED = "failed"
    NEEDS_CONFIRM = "needs_confirm"


@dataclass
class CleanupOperation:
    """清理操作记录"""
    action: str
    source: str
    target: Optional[str]
    size: int
    result: CleanupResult
    message: str
    timestamp: datetime


class FileCleaner:
    """文件清理器"""

    # 默认清理规则
    DEFAULT_RULES = {
        # 自动清理（无需确认）
        'auto_clean': {
            'cache_files': [
                '.DS_Store', 'Thumbs.db', 'desktop.ini', '.localized',
                '._*', '*~', '.fuse_hidden*', '.nfs*'
            ],
            'cache_dirs': [
                '__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache',
                '.npm', '.yarn', '.pnpm-store', '.gradle'
            ],
            'temp_extensions': ['.tmp', '.temp', '.cache', '.swp', '.swo'],
            'patterns': [
                r'^~\$.*',  # Office 临时文件
                r'.*\.bak\d*$',  # 备份文件
                r'.*\.old\d*$',  # 旧版本文件
            ]
        },
        # 需要确认
        'needs_confirm': {
            'old_files_days': 30,
            'large_files_mb': 100,
            'downloads_age_days': 90
        },
        # 保护措施
        'protected': {
            'paths': [
                '.git', '.svn', '.hg',
                '.claude', '.openclaw',
                '.ssh', '.gnupg',
                'node_modules', 'vendor'
            ],
            'extensions': [
                '.env', '.key', '.pem', '.p12', '.pfx'
            ]
        }
    }

    def __init__(
        self,
        quarantine_dir: Optional[str] = None,
        dry_run: bool = False,
        rules: Optional[Dict] = None
    ):
        """
        初始化清理器

        Args:
            quarantine_dir: 隔离区目录
            dry_run: 是否只预览不执行
            rules: 自定义清理规则
        """
        self.dry_run = dry_run
        self.rules = rules or self.DEFAULT_RULES
        self.operations: List[CleanupOperation] = []

        # 设置隔离区
        if quarantine_dir:
            self.quarantine_dir = Path(quarantine_dir).resolve()
        else:
            self.quarantine_dir = Path.home() / '.quarantine' / 'file-organization'

        if not self.dry_run:
            self.quarantine_dir.mkdir(parents=True, exist_ok=True)

    def _is_protected(self, path: str) -> bool:
        """检查路径是否受保护"""
        path_lower = path.lower()

        # 检查保护路径
        for protected in self.rules['protected']['paths']:
            if protected.lower() in path_lower:
                return True

        # 检查保护扩展名
        for ext in self.rules['protected']['extensions']:
            if path_lower.endswith(ext.lower()):
                return True

        return False

    def _is_cache_file(self, filename: str) -> bool:
        """判断是否为缓存文件"""
        import fnmatch

        name_lower = filename.lower()

        # 检查缓存文件名模式
        for pattern in self.rules['auto_clean']['cache_files']:
            if fnmatch.fnmatch(name_lower, pattern.lower()):
                return True

        return False

    def _is_temp_file(self, filename: str) -> bool:
        """判断是否为临时文件"""
        name_lower = filename.lower()

        # 检查临时扩展名
        for ext in self.rules['auto_clean']['temp_extensions']:
            if name_lower.endswith(ext):
                return True

        # 检查临时文件模式
        import re
        for pattern in self.rules['auto_clean']['patterns']:
            if re.match(pattern, filename, re.IGNORECASE):
                return True

        return False

    def _is_cache_dir(self, dirname: str) -> bool:
        """判断是否为缓存目录"""
        name_lower = dirname.lower()

        for cache_dir in self.rules['auto_clean']['cache_dirs']:
            if name_lower == cache_dir.lower():
                return True

        return False

    def _should_confirm(self, file_info: Dict) -> bool:
        """判断是否需要用户确认"""
        # 大文件
        size_mb = file_info.get('size', 0) / (1024 * 1024)
        if size_mb > self.rules['needs_confirm']['large_files_mb']:
            return True

        # 旧文件
        if 'modified_time' in file_info:
            age_days = (datetime.now() - datetime.fromtimestamp(file_info['modified_time'])).days
            if age_days > self.rules['needs_confirm']['old_files_days']:
                return True

        return False

    def _log_operation(
        self,
        action: str,
        source: str,
        target: Optional[str],
        size: int,
        result: CleanupResult,
        message: str
    ):
        """记录操作"""
        op = CleanupOperation(
            action=action,
            source=source,
            target=target,
            size=size,
            result=result,
            message=message,
            timestamp=datetime.now()
        )
        self.operations.append(op)

    def delete_file(self, filepath: str, require_confirm: bool = False) -> CleanupResult:
        """
        删除文件

        Args:
            filepath: 文件路径
            require_confirm: 是否需要确认

        Returns:
            操作结果
        """
        path = Path(filepath)

        if not path.exists():
            self._log_operation('delete', filepath, None, 0, CleanupResult.SKIPPED, '文件不存在')
            return CleanupResult.SKIPPED

        if self._is_protected(filepath):
            self._log_operation('delete', filepath, None, 0, CleanupResult.SKIPPED, '受保护文件')
            return CleanupResult.SKIPPED

        if require_confirm:
            self._log_operation('delete', filepath, None, path.stat().st_size,
                              CleanupResult.NEEDS_CONFIRM, '需要用户确认')
            return CleanupResult.NEEDS_CONFIRM

        size = path.stat().st_size

        if self.dry_run:
            self._log_operation('delete', filepath, None, size,
                              CleanupResult.SUCCESS, '[预览] 将删除文件')
            return CleanupResult.SUCCESS

        try:
            path.unlink()
            self._log_operation('delete', filepath, None, size,
                              CleanupResult.SUCCESS, '文件已删除')
            return CleanupResult.SUCCESS
        except Exception as e:
            self._log_operation('delete', filepath, None, size,
                              CleanupResult.FAILED, f'删除失败: {e}')
            return CleanupResult.FAILED

    def quarantine_file(self, filepath: str) -> CleanupResult:
        """
        将文件移入隔离区

        Args:
            filepath: 文件路径

        Returns:
            操作结果
        """
        path = Path(filepath)

        if not path.exists():
            self._log_operation('quarantine', filepath, None, 0,
                              CleanupResult.SKIPPED, '文件不存在')
            return CleanupResult.SKIPPED

        size = path.stat().st_size

        # 生成隔离区目标路径
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        relative_path = path.relative_to(Path.home()) if path.is_relative_to(Path.home()) else path.name
        quarantine_path = self.quarantine_dir / f"{timestamp}_{relative_path}"

        # 确保目标目录存在
        quarantine_path.parent.mkdir(parents=True, exist_ok=True)

        if self.dry_run:
            self._log_operation('quarantine', filepath, str(quarantine_path), size,
                              CleanupResult.SUCCESS, f'[预览] 将移入隔离区')
            return CleanupResult.SUCCESS

        try:
            # 如果目标已存在，添加序号
            counter = 1
            original_target = quarantine_path
            while quarantine_path.exists():
                quarantine_path = original_target.parent / f"{original_target.stem}_{counter}{original_target.suffix}"
                counter += 1

            shutil.move(str(path), str(quarantine_path))
            self._log_operation('quarantine', filepath, str(quarantine_path), size,
                              CleanupResult.SUCCESS, '文件已移入隔离区')
            return CleanupResult.SUCCESS
        except Exception as e:
            self._log_operation('quarantine', filepath, str(quarantine_path), size,
                              CleanupResult.FAILED, f'移动失败: {e}')
            return CleanupResult.FAILED

    def remove_empty_dirs(self, root_path: str, progress_callback: Callable = None) -> int:
        """
        删除空目录

        Args:
            root_path: 根目录
            progress_callback: 进度回调

        Returns:
            删除的目录数量
        """
        count = 0
        root = Path(root_path)

        # 从下往上遍历
        for dirpath, dirnames, filenames in os.walk(str(root), topdown=False):
            dir_path = Path(dirpath)

            # 跳过保护路径
            if self._is_protected(str(dir_path)):
                continue

            # 跳过隔离区
            if self.quarantine_dir in dir_path.parents or dir_path == self.quarantine_dir:
                continue

            # 检查是否为空
            try:
                if not any(dir_path.iterdir()):
                    if not self.dry_run:
                        dir_path.rmdir()

                    self._log_operation('remove_empty_dir', str(dir_path), None, 0,
                                      CleanupResult.SUCCESS,
                                      '[预览] 将删除空目录' if self.dry_run else '已删除空目录')
                    count += 1

                    if progress_callback:
                        progress_callback(count, str(dir_path))
            except Exception as e:
                self._log_operation('remove_empty_dir', str(dir_path), None, 0,
                                  CleanupResult.FAILED, f'删除失败: {e}')

        return count

    def clean_directory(self, target_path: str, mode: str = 'smart') -> Dict:
        """
        清理目录

        Args:
            target_path: 目标目录
            mode: 清理模式 ('safe', 'smart', 'aggressive')

        Returns:
            清理结果统计
        """
        target = Path(target_path).resolve()

        if not target.exists():
            raise FileNotFoundError(f"目标目录不存在: {target}")

        results = {
            'deleted': 0,
            'quarantined': 0,
            'skipped': 0,
            'failed': 0,
            'needs_confirm': 0,
            'space_reclaimed': 0
        }

        # 遍历目录
        for root, dirs, files in os.walk(str(target)):
            root_path = Path(root)

            # 跳过保护路径
            if self._is_protected(str(root_path)):
                continue

            # 检查缓存目录
            for dirname in dirs[:]:
                if self._is_cache_dir(dirname):
                    dir_path = root_path / dirname

                    if mode in ['smart', 'aggressive']:
                        # 删除整个缓存目录
                        size = sum(f.stat().st_size for f in dir_path.rglob('*') if f.is_file())

                        if not self.dry_run:
                            try:
                                shutil.rmtree(dir_path)
                            except Exception as e:
                                results['failed'] += 1
                                continue

                        results['deleted'] += 1
                        results['space_reclaimed'] += size
                        self._log_operation('delete_cache_dir', str(dir_path), None, size,
                                          CleanupResult.SUCCESS, f'删除缓存目录')
                        dirs.remove(dirname)

            # 处理文件
            for filename in files:
                filepath = root_path / filename

                if not filepath.exists():
                    continue

                file_info = {
                    'path': str(filepath),
                    'name': filename,
                    'size': filepath.stat().st_size,
                    'modified_time': filepath.stat().st_mtime
                }

                # 判断处理方式
                is_cache = self._is_cache_file(filename)
                is_temp = self._is_temp_file(filename)
                needs_confirm = self._should_confirm(file_info)

                if is_cache or is_temp:
                    # 缓存/临时文件：隔离或直接删除
                    if mode == 'safe':
                        result = self.quarantine_file(str(filepath))
                        if result == CleanupResult.SUCCESS:
                            results['quarantined'] += 1
                            results['space_reclaimed'] += file_info['size']
                        elif result == CleanupResult.SKIPPED:
                            results['skipped'] += 1
                        else:
                            results['failed'] += 1
                    else:
                        # smart/aggressive: 直接删除
                        result = self.delete_file(str(filepath))
                        if result == CleanupResult.SUCCESS:
                            results['deleted'] += 1
                            results['space_reclaimed'] += file_info['size']
                        elif result == CleanupResult.SKIPPED:
                            results['skipped'] += 1
                        else:
                            results['failed'] += 1

                elif needs_confirm and mode == 'aggressive':
                    # 激进模式：标记需要确认
                    results['needs_confirm'] += 1
                    self._log_operation('review', str(filepath), None, file_info['size'],
                                      CleanupResult.NEEDS_CONFIRM, '需要人工审查')

        # 删除空目录
        if mode in ['smart', 'aggressive']:
            empty_removed = self.remove_empty_dirs(str(target))
            results['empty_dirs_removed'] = empty_removed

        return results

    def get_operations_report(self) -> str:
        """生成操作报告"""
        lines = ["🧹 清理操作报告", "=" * 40]

        # 按结果分组
        success_ops = [op for op in self.operations if op.result == CleanupResult.SUCCESS]
        failed_ops = [op for op in self.operations if op.result == CleanupResult.FAILED]
        needs_confirm_ops = [op for op in self.operations if op.result == CleanupResult.NEEDS_CONFIRM]

        lines.append(f"\n✅ 成功: {len(success_ops)} 项")
        lines.append(f"❌ 失败: {len(failed_ops)} 项")
        lines.append(f"⚠️  需确认: {len(needs_confirm_ops)} 项")

        # 空间释放
        reclaimed = sum(op.size for op in success_ops if op.action in ['delete', 'quarantine'])
        for unit in ['B', 'KB', 'MB', 'GB']:
            if reclaimed < 1024:
                lines.append(f"\n💾 释放空间: {reclaimed:.1f} {unit}")
                break
            reclaimed /= 1024

        # 详细操作（失败项）
        if failed_ops:
            lines.append("\n❌ 失败项:")
            for op in failed_ops[:10]:  # 最多显示10个
                lines.append(f"  - {op.source}: {op.message}")
            if len(failed_ops) > 10:
                lines.append(f"  ... 还有 {len(failed_ops) - 10} 项")

        # 需确认项
        if needs_confirm_ops:
            lines.append("\n⚠️  需要确认:")
            for op in needs_confirm_ops[:5]:
                size_mb = op.size / (1024 * 1024)
                lines.append(f"  - {op.source} ({size_mb:.1f} MB)")
            if len(needs_confirm_ops) > 5:
                lines.append(f"  ... 还有 {len(needs_confirm_ops) - 5} 项")

        return '\n'.join(lines)

    def export_operations(self, output_path: str):
        """导出操作记录"""
        data = {
            'timestamp': datetime.now().isoformat(),
            'dry_run': self.dry_run,
            'quarantine_dir': str(self.quarantine_dir),
            'operations': [
                {
                    'action': op.action,
                    'source': op.source,
                    'target': op.target,
                    'size': op.size,
                    'result': op.result.value,
                    'message': op.message,
                    'timestamp': op.timestamp.isoformat()
                }
                for op in self.operations
            ]
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)


def main():
    """命令行入口"""
    import argparse

    parser = argparse.ArgumentParser(description='文件清理器')
    parser.add_argument('target', help='要清理的目标目录')
    parser.add_argument('-m', '--mode', choices=['safe', 'smart', 'aggressive'],
                       default='smart', help='清理模式')
    parser.add_argument('--dry-run', action='store_true', help='预览模式')
    parser.add_argument('--quarantine-dir', help='隔离区目录')
    parser.add_argument('-o', '--output', help='导出操作记录')

    args = parser.parse_args()

    cleaner = FileCleaner(
        quarantine_dir=args.quarantine_dir,
        dry_run=args.dry_run
    )

    print(f"{'[预览模式] ' if args.dry_run else ''}开始清理: {args.target}")
    print(f"模式: {args.mode}")
    print("-" * 40)

    results = cleaner.clean_directory(args.target, mode=args.mode)

    print("\n" + cleaner.get_operations_report())

    # 导出记录
    if args.output:
        cleaner.export_operations(args.output)
        print(f"\n操作记录已保存: {args.output}")

    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
