#!/usr/bin/env python3
"""
快照管理器 - Snapshot Manager

整理前自动保存目录结构快照，支持一键恢复到整理前的状态。
"""

import os
import json
import hashlib
import shutil
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, asdict
from enum import Enum


class SnapshotStatus(Enum):
    """快照状态"""
    ACTIVE = "active"
    RESTORED = "restored"
    EXPIRED = "expired"


@dataclass
class FileSnapshot:
    """单个文件的快照信息"""
    relative_path: str      # 相对于目标目录的路径
    original_path: str      # 绝对路径
    size: int
    mtime: float
    hash: Optional[str] = None
    operation: str = ""     # move, quarantine, delete

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'FileSnapshot':
        return cls(**data)


@dataclass
class Snapshot:
    """整理操作的完整快照"""
    id: str                 # 时间戳 ID
    timestamp: str          # ISO 格式时间
    target_path: str        # 被整理的目标目录
    description: str        # 快照描述
    files: List[FileSnapshot]
    status: SnapshotStatus

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'timestamp': self.timestamp,
            'target_path': self.target_path,
            'description': self.description,
            'files': [f.to_dict() for f in self.files],
            'status': self.status.value
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'Snapshot':
        files = [FileSnapshot.from_dict(f) for f in data.get('files', [])]
        return cls(
            id=data['id'],
            timestamp=data['timestamp'],
            target_path=data['target_path'],
            description=data.get('description', ''),
            files=files,
            status=SnapshotStatus(data.get('status', 'active'))
        )


class SnapshotManager:
    """快照管理器"""

    def __init__(
        self,
        snapshot_dir: Optional[str] = None,
        max_snapshots: int = 10,
        retention_days: int = 30
    ):
        """
        初始化快照管理器

        Args:
            snapshot_dir: 快照存储目录
            max_snapshots: 最大保留快照数量
            retention_days: 快照保留天数
        """
        if snapshot_dir:
            self.snapshot_dir = Path(snapshot_dir).expanduser()
        else:
            # 默认位置: ~/.openclaw/memory/file-organization-snapshots/
            self.snapshot_dir = Path.home() / '.openclaw' / 'memory' / 'file-organization-snapshots'

        self.max_snapshots = max_snapshots
        self.retention_days = retention_days
        self._ensure_dir()

    def _ensure_dir(self):
        """确保快照目录存在"""
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def _generate_id(self) -> str:
        """生成快照 ID"""
        return datetime.now().strftime('%Y%m%d_%H%M%S')

    def _calculate_hash(self, filepath: Path, chunk_size: int = 8192) -> Optional[str]:
        """计算文件哈希（用于验证完整性）"""
        try:
            sha256 = hashlib.sha256()
            with open(filepath, 'rb') as f:
                while chunk := f.read(chunk_size):
                    sha256.update(chunk)
            return sha256.hexdigest()[:16]  # 只取前16位节省空间
        except Exception:
            return None

    def create_snapshot(
        self,
        target_path: str,
        operations: List[Dict],
        description: str = ""
    ) -> Snapshot:
        """
        创建整理前的快照

        Args:
            target_path: 被整理的目标目录
            operations: 即将执行的操作列表
            description: 快照描述

        Returns:
            创建的快照对象
        """
        target = Path(target_path).resolve()
        snapshot_id = self._generate_id()

        files = []
        for op in operations:
            source = Path(op['source'])
            if not source.exists():
                continue

            try:
                stat = source.stat()
                rel_path = source.relative_to(target) if source.is_relative_to(target) else source.name

                file_snapshot = FileSnapshot(
                    relative_path=str(rel_path),
                    original_path=str(source),
                    size=stat.st_size,
                    mtime=stat.st_mtime,
                    hash=self._calculate_hash(source),
                    operation=op.get('action', 'unknown')
                )
                files.append(file_snapshot)
            except Exception as e:
                print(f"警告: 无法创建快照条目 {source}: {e}", file=os.sys.stderr)

        snapshot = Snapshot(
            id=snapshot_id,
            timestamp=datetime.now().isoformat(),
            target_path=str(target),
            description=description or f"整理操作快照 {snapshot_id}",
            files=files,
            status=SnapshotStatus.ACTIVE
        )

        # 保存快照
        self._save_snapshot(snapshot)

        # 清理旧快照
        self._cleanup_old_snapshots()

        return snapshot

    def _save_snapshot(self, snapshot: Snapshot):
        """保存快照到文件"""
        snapshot_file = self.snapshot_dir / f"{snapshot.id}.json"
        with open(snapshot_file, 'w', encoding='utf-8') as f:
            json.dump(snapshot.to_dict(), f, ensure_ascii=False, indent=2)

    def load_snapshot(self, snapshot_id: str) -> Optional[Snapshot]:
        """加载指定 ID 的快照"""
        snapshot_file = self.snapshot_dir / f"{snapshot_id}.json"
        if not snapshot_file.exists():
            return None

        with open(snapshot_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return Snapshot.from_dict(data)

    def list_snapshots(self, target_path: Optional[str] = None) -> List[Snapshot]:
        """
        列出所有快照

        Args:
            target_path: 如果指定，只返回该目录的快照

        Returns:
            快照列表（按时间倒序）
        """
        snapshots = []

        for snapshot_file in self.snapshot_dir.glob('*.json'):
            try:
                with open(snapshot_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    snapshot = Snapshot.from_dict(data)

                    # 如果指定了目标路径，进行过滤
                    if target_path:
                        snap_target = Path(snapshot.target_path).resolve()
                        req_target = Path(target_path).resolve()
                        if snap_target != req_target:
                            continue

                    snapshots.append(snapshot)
            except Exception as e:
                print(f"警告: 无法读取快照文件 {snapshot_file}: {e}", file=os.sys.stderr)

        # 按时间倒序排列
        snapshots.sort(key=lambda x: x.timestamp, reverse=True)
        return snapshots

    def get_latest_snapshot(self, target_path: Optional[str] = None) -> Optional[Snapshot]:
        """获取最近的快照"""
        snapshots = self.list_snapshots(target_path)
        return snapshots[0] if snapshots else None

    def restore_snapshot(
        self,
        snapshot_id: Optional[str] = None,
        dry_run: bool = False
    ) -> Tuple[bool, List[str]]:
        """
        恢复快照

        Args:
            snapshot_id: 快照 ID，如果为 None 则使用最近的快照
            dry_run: 是否只预览不执行

        Returns:
            (是否成功, 操作日志列表)
        """
        logs = []

        # 获取快照
        if snapshot_id:
            snapshot = self.load_snapshot(snapshot_id)
            if not snapshot:
                return False, [f"错误: 找不到快照 {snapshot_id}"]
        else:
            snapshot = self.get_latest_snapshot()
            if not snapshot:
                return False, ["错误: 没有可用的快照"]

        logs.append(f"📸 恢复快照: {snapshot.id}")
        logs.append(f"   时间: {snapshot.timestamp}")
        logs.append(f"   描述: {snapshot.description}")
        logs.append(f"   目标目录: {snapshot.target_path}")
        logs.append(f"   文件数量: {len(snapshot.files)}")

        if dry_run:
            logs.append("\n[预览模式] 将执行以下操作:")

        restored_count = 0
        failed_count = 0

        for file_snap in snapshot.files:
            original = Path(file_snap.original_path)
            current_location = None

            # 查找文件当前位置
            # 1. 检查是否在原位置
            if original.exists():
                current_location = original
                logs.append(f"  ✓ {file_snap.relative_path} 已在原位")
                continue

            # 2. 检查是否在隔离区
            quarantine_dir = Path.home() / '.quarantine' / 'file-organization'
            for quarantine_file in quarantine_dir.rglob('*'):
                if quarantine_file.is_file() and quarantine_file.name.endswith(file_snap.relative_path):
                    current_location = quarantine_file
                    break

            # 3. 检查其他可能位置（todo: 优化查找逻辑）

            if not current_location:
                logs.append(f"  ✗ {file_snap.relative_path} 找不到文件")
                failed_count += 1
                continue

            if dry_run:
                logs.append(f"  → {file_snap.relative_path} 将从 {current_location} 恢复到 {original}")
                restored_count += 1
                continue

            # 执行恢复
            try:
                # 确保目标目录存在
                original.parent.mkdir(parents=True, exist_ok=True)

                # 移动文件
                shutil.move(str(current_location), str(original))
                logs.append(f"  ✓ {file_snap.relative_path} 已恢复")
                restored_count += 1

            except Exception as e:
                logs.append(f"  ✗ {file_snap.relative_path} 恢复失败: {e}")
                failed_count += 1

        # 更新快照状态
        if not dry_run and restored_count > 0:
            snapshot.status = SnapshotStatus.RESTORED
            self._save_snapshot(snapshot)

        logs.append(f"\n恢复完成: {restored_count} 成功, {failed_count} 失败")

        return failed_count == 0, logs

    def _cleanup_old_snapshots(self):
        """清理旧快照"""
        snapshots = self.list_snapshots()

        # 1. 按数量清理，保留最近 max_snapshots 个
        if len(snapshots) > self.max_snapshots:
            for old_snapshot in snapshots[self.max_snapshots:]:
                if old_snapshot.status != SnapshotStatus.RESTORED:
                    snapshot_file = self.snapshot_dir / f"{old_snapshot.id}.json"
                    try:
                        snapshot_file.unlink()
                        print(f"清理旧快照: {old_snapshot.id}", file=os.sys.stderr)
                    except Exception:
                        pass

        # 2. 按时间清理，删除超过 retention_days 天的快照
        cutoff_date = datetime.now() - timedelta(days=self.retention_days)
        for snapshot in snapshots:
            snap_time = datetime.fromisoformat(snapshot.timestamp)
            if snap_time < cutoff_date and snapshot.status != SnapshotStatus.RESTORED:
                snapshot_file = self.snapshot_dir / f"{snapshot.id}.json"
                try:
                    snapshot_file.unlink()
                    print(f"清理过期快照: {snapshot.id}", file=os.sys.stderr)
                except Exception:
                    pass

    def delete_snapshot(self, snapshot_id: str) -> bool:
        """删除指定快照"""
        snapshot_file = self.snapshot_dir / f"{snapshot_id}.json"
        if snapshot_file.exists():
            try:
                snapshot_file.unlink()
                return True
            except Exception:
                pass
        return False


def main():
    """命令行入口"""
    import argparse

    parser = argparse.ArgumentParser(description='快照管理器')
    parser.add_argument('--list', action='store_true', help='列出所有快照')
    parser.add_argument('--restore', metavar='ID', nargs='?', const='latest',
                       help='恢复快照（不指定 ID 则恢复最近）')
    parser.add_argument('--target', help='指定目标目录')
    parser.add_argument('--dry-run', action='store_true', help='预览模式')
    parser.add_argument('--delete', metavar='ID', help='删除指定快照')

    args = parser.parse_args()

    manager = SnapshotManager()

    if args.list:
        snapshots = manager.list_snapshots(args.target)
        if not snapshots:
            print("没有可用的快照")
            return 0

        print(f"{'ID':<20} {'时间':<20} {'文件数':<8} {'状态':<10} {'描述'}")
        print("=" * 80)
        for snap in snapshots:
            time_str = snap.timestamp[:19].replace('T', ' ')
            print(f"{snap.id:<20} {time_str:<20} {len(snap.files):<8} "
                  f"{snap.status.value:<10} {snap.description[:30]}")

    elif args.restore:
        snapshot_id = None if args.restore == 'latest' else args.restore
        success, logs = manager.restore_snapshot(snapshot_id, dry_run=args.dry_run)
        print('\n'.join(logs))
        return 0 if success else 1

    elif args.delete:
        if manager.delete_snapshot(args.delete):
            print(f"已删除快照: {args.delete}")
        else:
            print(f"删除失败: {args.delete}")
            return 1

    else:
        parser.print_help()

    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
