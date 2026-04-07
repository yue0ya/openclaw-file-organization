#!/usr/bin/env python3
"""
项目目录检测器 - Project Detector

自动识别代码项目目录，保护项目内的文件不被随意移动。
"""

import os
from pathlib import Path
from typing import List, Dict, Optional, Set, Tuple
from dataclasses import dataclass
from enum import Enum
import json


class ProjectType(Enum):
    """项目类型"""
    PYTHON = "python"
    NODE_JS = "node.js"
    RUST = "rust"
    GO = "go"
    JAVA = "java"
    RUBY = "ruby"
    PHP = "php"
    FLUTTER = "flutter"
    UNITY = "unity"
    GIT_REPO = "git"
    GENERIC = "generic"


@dataclass
class ProjectInfo:
    """项目信息"""
    root_path: str
    project_type: ProjectType
    name: str
    signatures: List[str]
    confidence: float  # 0.0-1.0

    def to_dict(self) -> dict:
        return {
            'root_path': self.root_path,
            'project_type': self.project_type.value,
            'name': self.name,
            'signatures': self.signatures,
            'confidence': self.confidence
        }


class ProjectDetector:
    """项目目录检测器"""

    # 项目签名定义（按优先级排序）
    PROJECT_SIGNATURES = {
        ProjectType.PYTHON: {
            'files': [
                'requirements.txt',
                'setup.py',
                'pyproject.toml',
                'setup.cfg',
                'Pipfile',
                'poetry.lock',
                'environment.yml',
                'setup.py'
            ],
            'dirs': [
                '__pycache__',  # 注意：这是结果，不是项目标识
            ],
            'weight': 1.0
        },
        ProjectType.NODE_JS: {
            'files': [
                'package.json',
                'package-lock.json',
                'yarn.lock',
                'pnpm-lock.yaml',
                '.npmrc',
                'node_modules/.package-lock.json'
            ],
            'dirs': [
                'node_modules',
            ],
            'weight': 1.0
        },
        ProjectType.RUST: {
            'files': [
                'Cargo.toml',
                'Cargo.lock',
                'rust-toolchain'
            ],
            'dirs': [
                'target',
            ],
            'weight': 1.0
        },
        ProjectType.GO: {
            'files': [
                'go.mod',
                'go.sum',
                'go.work'
            ],
            'dirs': [
            ],
            'weight': 1.0
        },
        ProjectType.JAVA: {
            'files': [
                'pom.xml',
                'build.gradle',
                'gradlew',
                'settings.gradle'
            ],
            'dirs': [
                'src/main',
                'src/test',
            ],
            'weight': 1.0
        },
        ProjectType.RUBY: {
            'files': [
                'Gemfile',
                'Gemfile.lock',
                '*.gemspec',
                'Rakefile'
            ],
            'dirs': [
            ],
            'weight': 0.9
        },
        ProjectType.PHP: {
            'files': [
                'composer.json',
                'composer.lock',
                'artisan',  # Laravel
                'index.php'
            ],
            'dirs': [
                'vendor',
            ],
            'weight': 0.9
        },
        ProjectType.FLUTTER: {
            'files': [
                'pubspec.yaml',
                'pubspec.lock',
            ],
            'dirs': [
                'android',
                'ios',
                'lib',
            ],
            'weight': 1.0
        },
        ProjectType.UNITY: {
            'files': [
                'ProjectSettings/ProjectSettings.asset',
                '*.unity',
            ],
            'dirs': [
                'Assets',
                'ProjectSettings',
            ],
            'weight': 1.0
        },
        ProjectType.GIT_REPO: {
            'files': [
                '.git/config',
                '.git/HEAD',
            ],
            'dirs': [
                '.git',
            ],
            'weight': 0.5  # Git 是最弱的项目标识
        }
    }

    # 项目内部的保护模式
    PROTECTED_PATTERNS = {
        'source_dirs': [
            'src', 'source', 'lib', 'app', 'include',
            'main', 'test', 'tests', 'spec', '__tests__',
            'components', 'pages', 'views', 'controllers',
            'models', 'services', 'utils', 'helpers'
        ],
        'config_dirs': [
            'config', 'settings', 'conf',
            '.github', '.vscode', '.idea', '.vs'
        ],
        'asset_dirs': [
            'assets', 'resources', 'static', 'public',
            'images', 'fonts', 'styles', 'css', 'js'
        ]
    }

    def __init__(self, min_confidence: float = 0.4):
        """
        初始化项目检测器

        Args:
            min_confidence: 最小置信度阈值 (默认 0.4，允许单个强签名即可识别)
        """
        self.min_confidence = min_confidence
        self.detected_projects: Dict[str, ProjectInfo] = {}

    def detect_project(self, path: str, depth: int = 3) -> Optional[ProjectInfo]:
        """
        检测指定路径是否为项目目录

        Args:
            path: 要检测的路径
            depth: 向上搜索的最大深度

        Returns:
            项目信息，如果不是项目则返回 None
        """
        current = Path(path).resolve()

        # 向上搜索项目根目录
        for level in range(depth + 1):
            if current == Path.home() or current.parent == current:
                break

            project_info = self._check_project_root(current)
            if project_info and project_info.confidence >= self.min_confidence:
                return project_info

            current = current.parent

        return None

    def _check_project_root(self, root_path: Path) -> Optional[ProjectInfo]:
        """检查目录是否为项目根目录"""
        best_match = None
        best_score = 0.0
        best_type = None
        best_signatures = []

        for proj_type, signatures in self.PROJECT_SIGNATURES.items():
            score = 0.0
            found_signatures = []

            # 检查文件签名
            for file_pattern in signatures['files']:
                if '*' in file_pattern:
                    # 通配符模式
                    if any(root_path.glob(file_pattern)):
                        score += 0.5 * signatures['weight']
                        found_signatures.append(file_pattern)
                else:
                    # 具体文件
                    if (root_path / file_pattern).exists():
                        score += 0.5 * signatures['weight']
                        found_signatures.append(file_pattern)

            # 检查目录签名
            for dir_name in signatures['dirs']:
                if (root_path / dir_name).exists():
                    score += 0.3 * signatures['weight']
                    found_signatures.append(dir_name + '/')

            # 检查子目录中的文件（最多检查3层）
            if score < 1.0:
                for file_pattern in signatures['files']:
                    if '*' in file_pattern:
                        matches = list(root_path.rglob(file_pattern))
                        if matches:
                            # 只计算前3个匹配
                            score += min(0.2 * len(matches[:3]), 0.6) * signatures['weight']

            if score > best_score:
                best_score = score
                best_type = proj_type
                best_signatures = found_signatures

        if best_score > 0 and best_type:
            # 计算置信度（归一化到 0-1）
            confidence = min(best_score / 1.5, 1.0)

            return ProjectInfo(
                root_path=str(root_path),
                project_type=best_type,
                name=root_path.name,
                signatures=best_signatures,
                confidence=confidence
            )

        return None

    def scan_for_projects(
        self,
        base_path: str,
        max_depth: int = 2
    ) -> List[ProjectInfo]:
        """
        扫描目录下的所有项目

        Args:
            base_path: 基础目录
            max_depth: 最大扫描深度

        Returns:
            项目列表
        """
        projects = []
        base = Path(base_path).resolve()

        if not base.exists():
            return projects

        # 首先检查 base 本身是否是项目
        root_project = self._check_project_root(base)
        if root_project and root_project.confidence >= self.min_confidence:
            projects.append(root_project)
            return projects  # 如果 base 是项目，不再扫描子目录

        # 扫描子目录
        for item in base.iterdir():
            if item.is_dir() and not item.name.startswith('.'):
                project = self._check_project_root(item)
                if project and project.confidence >= self.min_confidence:
                    projects.append(project)

                # 递归扫描（如果未达到最大深度）
                if max_depth > 1:
                    sub_projects = self.scan_for_projects(
                        str(item),
                        max_depth=max_depth - 1
                    )
                    # 过滤掉已经检测到的项目子目录
                    for sub_proj in sub_projects:
                        is_subproject = any(
                            sub_proj.root_path.startswith(p.root_path + os.sep)
                            for p in projects
                        )
                        if not is_subproject:
                            projects.append(sub_proj)

        return projects

    def is_inside_project(self, file_path: str) -> Tuple[bool, Optional[ProjectInfo]]:
        """
        检查文件是否在项目内部

        Args:
            file_path: 文件路径

        Returns:
            (是否在项目内, 项目信息)
        """
        file_path = Path(file_path).resolve()

        # 检查是否在已检测的项目中
        for project_root, project_info in self.detected_projects.items():
            try:
                file_path.relative_to(project_root)
                return True, project_info
            except ValueError:
                continue

        # 动态检测
        project_info = self.detect_project(str(file_path.parent))
        if project_info:
            self.detected_projects[project_info.root_path] = project_info
            return True, project_info

        return False, None

    def should_protect_path(self, path: str) -> Tuple[bool, Optional[str]]:
        """
        判断路径是否应该被保护

        Args:
            path: 路径

        Returns:
            (是否保护, 保护原因)
        """
        path_obj = Path(path).resolve()

        # 检查是否是项目内的源文件
        is_in_project, project_info = self.is_inside_project(path)

        if not is_in_project:
            return False, None

        # 获取相对于项目根的路径（使用 resolve 确保路径格式一致）
        try:
            root_path = Path(project_info.root_path).resolve()
            rel_path = path_obj.relative_to(root_path)
        except ValueError:
            return False, None

        # 检查是否在受保护的子目录中
        first_part = rel_path.parts[0] if rel_path.parts else ""

        # 源代码目录
        if first_part in self.PROTECTED_PATTERNS['source_dirs']:
            return True, f"项目源代码目录 ({project_info.project_type.value})"

        # 配置目录
        if first_part in self.PROTECTED_PATTERNS['config_dirs']:
            return True, f"项目配置目录 ({project_info.project_type.value})"

        # 资源目录
        if first_part in self.PROTECTED_PATTERNS['asset_dirs']:
            return True, f"项目资源目录 ({project_info.project_type.value})"

        # 根目录下的文件通常很重要
        if len(rel_path.parts) == 1:
            return True, f"项目根目录文件 ({project_info.project_type.value})"

        return False, None

    def get_project_summary(self) -> Dict:
        """获取检测到的项目摘要"""
        return {
            'total_projects': len(self.detected_projects),
            'projects': [p.to_dict() for p in self.detected_projects.values()]
        }

    def clear_cache(self):
        """清除项目缓存"""
        self.detected_projects.clear()


def main():
    """命令行入口"""
    import argparse

    parser = argparse.ArgumentParser(description='项目目录检测器')
    parser.add_argument('path', help='要检测的路径')
    parser.add_argument('--scan-depth', type=int, default=2,
                       help='扫描深度 (默认: 2)')
    parser.add_argument('--min-confidence', type=float, default=0.4,
                       help='最小置信度 (默认: 0.4)')
    parser.add_argument('--check-file', metavar='FILE',
                       help='检查特定文件是否在项目内')

    args = parser.parse_args()

    detector = ProjectDetector(min_confidence=args.min_confidence)

    if args.check_file:
        is_inside, project_info = detector.is_inside_project(args.check_file)
        if is_inside:
            print(f"✅ 文件在项目内:")
            print(f"   项目: {project_info.name}")
            print(f"   类型: {project_info.project_type.value}")
            print(f"   根目录: {project_info.root_path}")
            print(f"   置信度: {project_info.confidence:.2f}")

            # 检查是否应该保护
            should_protect, reason = detector.should_protect_path(args.check_file)
            if should_protect:
                print(f"   ⚠️  保护: {reason}")
            else:
                print(f"   ✅ 可以移动")
        else:
            print("❌ 文件不在任何项目内")

    else:
        # 扫描项目
        print(f"🔍 扫描目录: {args.path}")
        print(f"   扫描深度: {args.scan_depth}")
        print(f"   最小置信度: {args.min_confidence}")
        print()

        projects = detector.scan_for_projects(args.path, max_depth=args.scan_depth)

        if not projects:
            print("未发现项目")
            return 0

        print(f"发现 {len(projects)} 个项目:")
        print("=" * 80)

        for proj in sorted(projects, key=lambda p: p.confidence, reverse=True):
            print(f"\n📁 {proj.name}")
            print(f"   类型: {proj.project_type.value}")
            print(f"   路径: {proj.root_path}")
            print(f"   置信度: {proj.confidence:.2f}")
            print(f"   签名: {', '.join(proj.signatures[:5])}")

    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
