#!/usr/bin/env python3
"""
文件智能整理主控 - Organizer

整合扫描、分类、清理功能，提供统一的文件管理接口。
"""

import os
import sys
import json
import shutil
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, asdict

# 导入子模块
from scanner import FileScanner
from categorizer import FileCategorizer, ActionType
from cleaner import FileCleaner, CleanupResult
from snapshot import SnapshotManager, SnapshotStatus
from memory import PreferenceMemory, UserPreference
from project_detector import ProjectDetector, ProjectInfo


@dataclass
class Operation:
    """操作记录"""
    id: str
    action: str
    source: str
    target: Optional[str]
    size: int
    status: str  # pending, completed, failed, skipped
    message: str = ""
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


class FileOrganizer:
    """文件智能整理器"""

    def __init__(
        self,
        target_path: str,
        mode: str = 'smart',
        dry_run: bool = True,
        config_path: Optional[str] = None,
        base_dir: Optional[str] = None,
        apply_preferences: bool = True,
        learn_preferences: bool = True,
        protect_projects: bool = True
    ):
        """
        初始化整理器

        Args:
            target_path: 目标目录
            mode: 工作模式 ('scan', 'clean', 'organize', 'smart')
            dry_run: 是否只预览
            config_path: 自定义配置
            base_dir: 基础目录
            apply_preferences: 是否应用已学习的用户偏好
            learn_preferences: 是否学习新的用户偏好
        """
        self.target_path = Path(target_path).resolve()
        self.mode = mode
        self.dry_run = dry_run
        self.config_path = config_path
        self.base_dir = Path(base_dir) if base_dir else Path.home()

        # 组件实例
        self.scanner: Optional[FileScanner] = None
        self.categorizer: Optional[FileCategorizer] = None
        self.cleaner: Optional[FileCleaner] = None
        self.snapshot_manager: Optional[SnapshotManager] = None
        self.preference_memory: Optional[PreferenceMemory] = None
        self.project_detector: Optional[ProjectDetector] = None

        # 设置
        self.apply_preferences: bool = apply_preferences
        self.learn_preferences: bool = learn_preferences
        self.protect_projects: bool = protect_projects
        self.protected_files: List[str] = []  # 被保护的项目内文件

        # 操作记录
        self.operations: List[Operation] = []
        self.plan: Optional[Dict] = None

        # 日志
        self.logs: List[str] = []

    def log(self, message: str):
        """记录日志"""
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        log_line = f"[{timestamp}] {message}"
        self.logs.append(log_line)
        print(log_line)

    def step1_scan(self, progress_callback: Callable = None) -> bool:
        """
        第一步：扫描文件

        Returns:
            是否成功
        """
        self.log(f"🔍 开始扫描: {self.target_path}")

        # 初始化项目检测器
        if self.protect_projects:
            self.project_detector = ProjectDetector()
            projects = self.project_detector.scan_for_projects(str(self.target_path))
            if projects:
                self.log(f"📁 发现 {len(projects)} 个项目目录，将自动保护:")
                for proj in projects:
                    self.log(f"   - {proj.name} ({proj.project_type.value})")

        # 初始化 Memory
        if self.apply_preferences or self.learn_preferences:
            try:
                self.preference_memory = PreferenceMemory()
                prefs_stats = self.preference_memory.get_stats()
                if prefs_stats['total_preferences'] > 0:
                    self.log(f"🧠 加载了 {prefs_stats['total_preferences']} 条用户偏好")
            except Exception as e:
                self.log(f"⚠️  加载 Memory 失败: {e}")

        self.scanner = FileScanner(
            target_path=str(self.target_path),
            min_size=0,
            include_hidden=True
        )

        def internal_progress(count, path):
            if progress_callback:
                progress_callback('scan', count, path)

        try:
            self.scanner.scan(progress_callback=internal_progress)
            self.log(f"✅ 扫描完成: 发现 {len(self.scanner.files)} 个文件")

            # 过滤项目内文件（如果启用保护）
            if self.protect_projects and self.project_detector:
                protected_count = 0
                protected_projects = set()
                filtered_files = []

                for file_info in self.scanner.files:
                    should_protect, reason = self.project_detector.should_protect_path(file_info.path)
                    if should_protect:
                        self.protected_files.append(file_info.path)
                        is_in_project, proj_info = self.project_detector.is_inside_project(file_info.path)
                        if proj_info:
                            protected_projects.add(proj_info.name)
                        protected_count += 1
                    else:
                        filtered_files.append(file_info)

                if protected_count > 0:
                    self.scanner.files = filtered_files
                    self.log(f"🛡️  保护项目文件: 跳过 {protected_count} 个项目内文件")
                    self.log(f"   涉及项目: {', '.join(protected_projects)}")

            # 显示摘要
            summary = self.scanner.get_summary()
            self.log(f"   总大小: {summary['total_size_human']}")
            self.log(f"   临时文件: {summary['temp_files']['count']} 个")
            self.log(f"   重复文件: {summary['duplicates']['count']} 个")

            return True

        except Exception as e:
            self.log(f"❌ 扫描失败: {e}")
            return False

    def step2_categorize(self, progress_callback: Callable = None) -> bool:
        """
        第二步：分类文件

        Returns:
            是否成功
        """
        if not self.scanner or not self.scanner.files:
            self.log("❌ 请先执行扫描")
            return False

        self.log("📂 开始分类...")

        self.categorizer = FileCategorizer(
            config_path=self.config_path,
            base_dir=str(self.base_dir)
        )

        # 转换文件信息为字典
        files_info = [f.to_dict() for f in self.scanner.files]

        # 分类
        categorized = self.categorizer.categorize_batch(files_info)

        # 生成操作计划
        self.plan = self.categorizer.generate_operation_plan(categorized)

        self.log(f"✅ 分类完成")
        self.log(f"\n{self.plan['summary']}")

        if progress_callback:
            progress_callback('categorize', len(categorized), None)

        return True

    def step3_execute(self, confirm_callback: Callable = None, progress_callback: Callable = None) -> bool:
        """
        第三步：执行操作

        Args:
            confirm_callback: 确认回调，接收操作信息返回是否执行
            progress_callback: 进度回调

        Returns:
            是否成功
        """
        if not self.plan:
            self.log("❌ 没有可执行的计划")
            return False

        operations = self.plan['operations']
        op_id = 0

        # 创建隔离区
        quarantine_dir = self.base_dir / '.quarantine' / 'file-organization'
        if not self.dry_run:
            quarantine_dir.mkdir(parents=True, exist_ok=True)

        # 创建快照（仅在非预览模式下）
        if not self.dry_run:
            self.log("📸 创建整理前快照...")
            self.snapshot_manager = SnapshotManager()

            # 收集所有将要移动/删除的文件操作
            all_operations = []
            for action_type in ['move', 'quarantine', 'delete']:
                all_operations.extend(operations.get(action_type, []))

            if all_operations:
                snapshot = self.snapshot_manager.create_snapshot(
                    target_path=str(self.target_path),
                    operations=all_operations,
                    description=f"整理操作 {datetime.now().strftime('%Y-%m-%d %H:%M')}"
                )
                self.log(f"✅ 快照已创建: {snapshot.id}")
                self.log(f"   包含 {len(snapshot.files)} 个文件，可随时用 --undo 恢复")

        # 执行删除操作（缓存/临时文件）
        for op in operations.get('delete', []):
            op_id += 1
            op_record = Operation(
                id=f"DEL-{op_id:04d}",
                action='delete',
                source=op['source'],
                target=None,
                size=op['size'],
                status='pending'
            )

            # 确认回调
            if confirm_callback:
                if not confirm_callback(op_record):
                    op_record.status = 'skipped'
                    op_record.message = '用户跳过'
                    self.operations.append(op_record)
                    continue

            if self.dry_run:
                op_record.status = 'completed'
                op_record.message = '[预览] 将删除'
            else:
                try:
                    path = Path(op['source'])
                    if path.exists():
                        path.unlink()
                        op_record.status = 'completed'
                        op_record.message = '已删除'
                    else:
                        op_record.status = 'skipped'
                        op_record.message = '文件不存在'
                except Exception as e:
                    op_record.status = 'failed'
                    op_record.message = str(e)

            self.operations.append(op_record)

            if progress_callback:
                progress_callback('execute', op_id, op['source'])

        # 执行隔离操作
        for op in operations.get('quarantine', []):
            op_id += 1
            op_record = Operation(
                id=f"QUA-{op_id:04d}",
                action='quarantine',
                source=op['source'],
                target=str(quarantine_dir),
                size=op['size'],
                status='pending'
            )

            if self.dry_run:
                op_record.status = 'completed'
                op_record.message = '[预览] 将移入隔离区'
            else:
                try:
                    source = Path(op['source'])
                    if source.exists():
                        # 生成目标路径
                        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                        filename = f"{timestamp}_{source.name}"
                        target = quarantine_dir / filename

                        # 确保目录存在
                        target.parent.mkdir(parents=True, exist_ok=True)

                        shutil.move(str(source), str(target))
                        op_record.target = str(target)
                        op_record.status = 'completed'
                        op_record.message = '已移入隔离区'
                    else:
                        op_record.status = 'skipped'
                        op_record.message = '文件不存在'
                except Exception as e:
                    op_record.status = 'failed'
                    op_record.message = str(e)

            self.operations.append(op_record)

            if progress_callback:
                progress_callback('execute', op_id, op['source'])

        # 执行移动操作
        for op in operations.get('move', []):
            op_id += 1
            op_record = Operation(
                id=f"MOV-{op_id:04d}",
                action='move',
                source=op['source'],
                target=op['target'],
                size=op['size'],
                status='pending'
            )

            # 确认回调
            if confirm_callback:
                if not confirm_callback(op_record):
                    op_record.status = 'skipped'
                    op_record.message = '用户跳过'
                    self.operations.append(op_record)
                    continue

            if not op['target']:
                op_record.status = 'skipped'
                op_record.message = '无目标路径'
                self.operations.append(op_record)
                continue

            if self.dry_run:
                op_record.status = 'completed'
                op_record.message = '[预览] 将移动'
            else:
                try:
                    source = Path(op['source'])
                    target = Path(op['target'])

                    if source.exists():
                        # 确保目标目录存在
                        target.parent.mkdir(parents=True, exist_ok=True)

                        # 如果目标已存在，添加序号
                        counter = 1
                        original_target = target
                        while target.exists():
                            stem = original_target.stem
                            suffix = original_target.suffix
                            target = original_target.parent / f"{stem}_{counter}{suffix}"
                            counter += 1

                        shutil.move(str(source), str(target))
                        op_record.target = str(target)
                        op_record.status = 'completed'
                        op_record.message = '已移动'
                    else:
                        op_record.status = 'skipped'
                        op_record.message = '源文件不存在'
                except Exception as e:
                    op_record.status = 'failed'
                    op_record.message = str(e)

            self.operations.append(op_record)

            if progress_callback:
                progress_callback('execute', op_id, op['source'])

        # 清理空目录
        if self.mode in ['smart', 'organize']:
            self.cleaner = FileCleaner(dry_run=self.dry_run)
            empty_count = self.cleaner.remove_empty_dirs(str(self.target_path))
            if empty_count > 0:
                self.log(f"🗑️  删除了 {empty_count} 个空目录")

        # 记录放置位置到 Memory（学习用户偏好）
        if not self.dry_run and self.learn_preferences:
            self._record_placements_to_memory()

        return True

    def _record_placements_to_memory(self):
        """记录文件放置位置到 Memory"""
        try:
            if not self.preference_memory:
                self.preference_memory = PreferenceMemory()

            recorded_count = 0
            for op in self.operations:
                if op.status == 'completed' and op.action in ['move', 'quarantine']:
                    source_path = Path(op.source)
                    target_path = Path(op.target) if op.target else None

                    if source_path.exists() or target_path:
                        self.preference_memory.record_placement(
                            filename=source_path.name,
                            source_dir=str(source_path.parent),
                            target_dir=str(target_path.parent) if target_path else str(self.base_dir / '.quarantine'),
                            category='unknown'  # 可以从 plan 中获取更详细的分类
                        )
                        recorded_count += 1

            if recorded_count > 0:
                self.log(f"🧠 已记录 {recorded_count} 个文件放置位置到 Memory")
        except Exception as e:
            self.log(f"⚠️  记录 Memory 时出错: {e}")

    def generate_report(self) -> str:
        """生成执行报告"""
        lines = ["\n" + "=" * 50]
        lines.append("📊 文件整理报告")
        lines.append("=" * 50)

        # 执行模式
        lines.append(f"\n模式: {self.mode}")
        lines.append(f"预览模式: {'是' if self.dry_run else '否'}")
        lines.append(f"目标目录: {self.target_path}")

        # 操作统计
        if self.operations:
            completed = sum(1 for op in self.operations if op.status == 'completed')
            failed = sum(1 for op in self.operations if op.status == 'failed')
            skipped = sum(1 for op in self.operations if op.status == 'skipped')

            lines.append(f"\n操作统计:")
            lines.append(f"  成功: {completed}")
            lines.append(f"  失败: {failed}")
            lines.append(f"  跳过: {skipped}")

            # 空间变化
            moved_size = sum(op.size for op in self.operations
                           if op.status == 'completed' and op.action in ['move', 'quarantine'])
            deleted_size = sum(op.size for op in self.operations
                             if op.status == 'completed' and op.action == 'delete')

            if deleted_size > 0:
                size_mb = deleted_size / (1024 * 1024)
                lines.append(f"\n💾 释放空间: {size_mb:.1f} MB")

        # 分类统计
        if self.plan:
            lines.append(f"\n分类分布:")
            for cat, count in sorted(self.plan['stats']['by_category'].items()):
                lines.append(f"  {cat}: {count} 个文件")

        # 被保护的项目文件
        if self.protected_files:
            lines.append(f"\n🛡️  保护的项目文件: {len(self.protected_files)} 个")

        # 失败项详情
        failed_ops = [op for op in self.operations if op.status == 'failed']
        if failed_ops:
            lines.append(f"\n❌ 失败项 ({len(failed_ops)}):")
            for op in failed_ops[:5]:
                lines.append(f"  - {op.source}")
                lines.append(f"    {op.message}")
            if len(failed_ops) > 5:
                lines.append(f"  ... 还有 {len(failed_ops) - 5} 项")

        lines.append("\n" + "=" * 50)

        return '\n'.join(lines)

    def export_report(self, output_path: str):
        """导出详细报告"""
        data = {
            'timestamp': datetime.now().isoformat(),
            'target': str(self.target_path),
            'mode': self.mode,
            'dry_run': self.dry_run,
            'plan': self.plan,
            'operations': [
                {
                    'id': op.id,
                    'action': op.action,
                    'source': op.source,
                    'target': op.target,
                    'size': op.size,
                    'status': op.status,
                    'message': op.message,
                    'timestamp': op.timestamp.isoformat()
                }
                for op in self.operations
            ],
            'logs': self.logs
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def run(self, auto_confirm: bool = False) -> bool:
        """
        执行完整流程

        Args:
            auto_confirm: 是否自动确认（非预览模式下）

        Returns:
            是否成功
        """
        # 步骤1: 扫描
        if not self.step1_scan():
            return False

        # 步骤2: 分类
        if not self.step2_categorize():
            return False

        # 步骤3: 执行
        def confirm_callback(op: Operation) -> bool:
            if auto_confirm:
                return True
            # 这里可以添加交互式确认逻辑
            return True

        if not self.step3_execute(confirm_callback=confirm_callback):
            return False

        # 生成报告
        print(self.generate_report())

        return True


def interactive_confirm(op: Operation) -> bool:
    """交互式确认"""
    print(f"\n{'='*40}")
    print(f"操作: {op.action.upper()}")
    print(f"源文件: {op.source}")
    if op.target:
        print(f"目标: {op.target}")
    print(f"大小: {op.size / (1024*1024):.1f} MB")
    print(f"{'='*40}")

    while True:
        choice = input("执行此操作? [Y/n/a/q]: ").strip().lower()
        if choice in ['y', '']:
            return True
        elif choice == 'n':
            return False
        elif choice == 'a':
            return True  # 全部执行
        elif choice == 'q':
            sys.exit(0)


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(
        description='文件智能整理器 - 扫描、分类、清理一站式文件管理',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 预览模式（推荐首次使用）
  python organizer.py ~/Desktop --dry-run

  # 智能整理
  python organizer.py ~/Downloads --mode smart

  # 仅清理缓存
  python organizer.py ~/Projects --mode clean

  # 使用自定义配置
  python organizer.py ~/Documents --config my-rules.yaml

  # 恢复快照
  python organizer.py ~/Desktop --undo
        """
    )

    parser.add_argument('target', nargs='?', help='要整理的目标目录（--undo 时可省略）')
    parser.add_argument('-m', '--mode',
                       choices=['scan', 'clean', 'organize', 'smart'],
                       default='smart',
                       help='工作模式 (默认: smart)')
    parser.add_argument('--dry-run', action='store_true',
                       help='预览模式，不实际执行操作')
    parser.add_argument('-c', '--config', help='自定义规则配置文件')
    parser.add_argument('--base-dir', help='基础目录（默认: 用户主目录）')
    parser.add_argument('-o', '--output', help='导出详细报告')
    parser.add_argument('-y', '--yes', action='store_true',
                       help='自动确认所有操作（非交互模式）')
    parser.add_argument('-v', '--verbose', action='store_true',
                       help='显示详细日志')
    parser.add_argument('--no-learn', action='store_true',
                       help='不学习用户偏好')
    parser.add_argument('--no-apply-prefs', action='store_true',
                       help='不应用已学习的用户偏好')
    parser.add_argument('--undo', metavar='SNAPSHOT_ID', nargs='?', const='latest',
                       help='恢复快照（不指定 ID 则恢复最近的快照）')
    parser.add_argument('--list-snapshots', action='store_true',
                       help='列出所有可用的快照')
    parser.add_argument('--force-organize-projects', action='store_true',
                       help='强制整理项目内的文件（默认会保护项目目录）')

    args = parser.parse_args()

    # 处理 --list-snapshots
    if args.list_snapshots:
        from snapshot import SnapshotManager
        manager = SnapshotManager()
        snapshots = manager.list_snapshots()
        if not snapshots:
            print("📸 没有可用的快照")
            return 0

        print(f"\n{'ID':<20} {'时间':<20} {'文件数':<8} {'状态':<10} {'目标目录'}")
        print("=" * 100)
        for snap in snapshots[:10]:  # 只显示最近10个
            time_str = snap.timestamp[:19].replace('T', ' ')
            target_short = snap.target_path[:40] + "..." if len(snap.target_path) > 40 else snap.target_path
            print(f"{snap.id:<20} {time_str:<20} {len(snap.files):<8} "
                  f"{snap.status.value:<10} {target_short}")

        if len(snapshots) > 10:
            print(f"\n... 还有 {len(snapshots) - 10} 个快照")
        return 0

    # 处理 --undo
    if args.undo:
        from snapshot import SnapshotManager
        manager = SnapshotManager()

        snapshot_id = None if args.undo == 'latest' else args.undo

        # 如果指定了目标目录，尝试找到该目录的快照
        if args.target:
            snapshots = manager.list_snapshots(args.target)
            if snapshots and not snapshot_id:
                snapshot_id = snapshots[0].id

        print("🔄 恢复快照...")
        success, logs = manager.restore_snapshot(snapshot_id, dry_run=args.dry_run)
        print('\n'.join(logs))
        return 0 if success else 1

    # 验证目标目录（正常整理流程）
    if not args.target:
        print("❌ 错误: 请指定目标目录")
        parser.print_help()
        return 1

    target = Path(args.target)
    if not target.exists():
        print(f"❌ 错误: 目录不存在: {args.target}")
        return 1

    if not target.is_dir():
        print(f"❌ 错误: 不是目录: {args.target}")
        return 1

    # 创建整理器
    organizer = FileOrganizer(
        target_path=str(target),
        mode=args.mode,
        dry_run=args.dry_run,
        config_path=args.config,
        base_dir=args.base_dir,
        apply_preferences=not args.no_apply_prefs,
        learn_preferences=not args.no_learn,
        protect_projects=not args.force_organize_projects
    )

    print(f"🚀 文件智能整理器")
    print(f"{'='*50}")
    print(f"目标: {target}")
    print(f"模式: {args.mode}")
    print(f"{'='*50}\n")

    # 执行
    try:
        success = organizer.run(auto_confirm=args.yes)

        # 导出报告
        if args.output:
            organizer.export_report(args.output)
            print(f"\n📄 详细报告已保存: {args.output}")

        return 0 if success else 1

    except KeyboardInterrupt:
        print("\n\n⚠️  用户中断")
        return 130
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
