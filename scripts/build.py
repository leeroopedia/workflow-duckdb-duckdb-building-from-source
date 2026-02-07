#!/usr/bin/env python3
"""
Build DuckDB from source.

Main entry point for the build pipeline. Clones (or uses existing)
DuckDB source code and runs the full build process.

Usage:
    python scripts/build.py
    python scripts/build.py --config config/default.yaml
    python scripts/build.py --build-type Debug --no-ninja
    python scripts/build.py --extensions json httpfs --test-suite all
    python scripts/build.py --help
"""

import argparse
import logging
import subprocess
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.pipeline import BuildPipeline, PipelineConfig

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-5s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def load_yaml_config(config_path: Path) -> dict:
    """Load configuration from a YAML file."""
    try:
        import yaml
    except ImportError:
        logger.warning(
            "PyYAML not installed. Install with: pip install pyyaml"
        )
        return {}

    with open(config_path) as f:
        return yaml.safe_load(f) or {}


def clone_source(git_url: str, git_ref: str, clone_dir: Path) -> Path:
    """
    Clone or update the DuckDB source repository.

    Args:
        git_url: Git repository URL.
        git_ref: Branch, tag, or commit to checkout.
        clone_dir: Directory to clone into.

    Returns:
        Path to the source directory.
    """
    if clone_dir.exists() and (clone_dir / ".git").exists():
        logger.info("Source directory exists, fetching updates...")
        subprocess.run(
            ["git", "fetch", "--tags"],
            cwd=clone_dir,
            check=True,
        )
        subprocess.run(
            ["git", "checkout", git_ref],
            cwd=clone_dir,
            check=True,
        )
        logger.info("Checked out %s", git_ref)
    else:
        logger.info("Cloning DuckDB from %s (ref: %s)...", git_url, git_ref)
        subprocess.run(
            ["git", "clone", "--depth=1", "--branch", git_ref, git_url, str(clone_dir)],
            check=True,
        )
        logger.info("Clone complete.")

    return clone_dir


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--config",
        type=Path,
        default=PROJECT_ROOT / "config" / "default.yaml",
        help="Path to YAML config file (default: config/default.yaml)",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        help="Path to existing DuckDB source (skip cloning)",
    )
    parser.add_argument(
        "--git-url",
        default="https://github.com/duckdb/duckdb.git",
        help="Git URL for DuckDB source",
    )
    parser.add_argument(
        "--git-ref",
        default="main",
        help="Git branch/tag/commit to build (default: main)",
    )
    parser.add_argument(
        "--build-type",
        choices=["Release", "Debug", "RelWithDebInfo", "RelAssert"],
        help="CMake build type (default: Release)",
    )
    parser.add_argument(
        "--no-ninja",
        action="store_true",
        help="Use Unix Makefiles instead of Ninja",
    )
    parser.add_argument(
        "--no-ccache",
        action="store_true",
        help="Disable ccache",
    )
    parser.add_argument(
        "--no-unity",
        action="store_true",
        help="Disable unity builds",
    )
    parser.add_argument(
        "-j", "--jobs",
        type=int,
        default=0,
        help="Number of parallel build jobs (0 = auto)",
    )
    parser.add_argument(
        "--extensions",
        nargs="+",
        default=[],
        help="Additional extensions to build (e.g., json httpfs)",
    )
    parser.add_argument(
        "--skip-extensions",
        nargs="+",
        default=[],
        help="Extensions to skip",
    )
    parser.add_argument(
        "--no-tests",
        action="store_true",
        help="Skip running tests after build",
    )
    parser.add_argument(
        "--test-suite",
        choices=["fast", "all"],
        default="fast",
        help="Test suite to run (default: fast)",
    )
    parser.add_argument(
        "--install-deps",
        action="store_true",
        help="Automatically install missing system packages",
    )
    parser.add_argument(
        "-D",
        action="append",
        dest="cmake_vars",
        default=[],
        metavar="VAR=VALUE",
        help="Additional CMake variable (can be repeated)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose (debug) logging",
    )

    return parser.parse_args()


def main() -> int:
    """Main entry point."""
    args = parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Load YAML config as base
    yaml_config = {}
    if args.config.exists():
        yaml_config = load_yaml_config(args.config)
        logger.info("Loaded config from %s", args.config)

    # Build pipeline config from YAML + CLI args
    build_cfg = yaml_config.get("build", {})
    source_cfg = yaml_config.get("source", {})
    ext_cfg = yaml_config.get("extensions", {})
    env_cfg = yaml_config.get("environment", {})
    test_cfg = yaml_config.get("test", {})

    # Parse extra CMake variables from -D flags
    cmake_variables = yaml_config.get("cmake_variables", {}) or {}
    for var in args.cmake_vars:
        if "=" in var:
            key, value = var.split("=", 1)
            cmake_variables[key] = value

    # Determine source directory
    source_dir = args.source_dir or Path(
        source_cfg.get("clone_dir", "./duckdb-source")
    )

    # Determine build settings (CLI overrides YAML)
    config = PipelineConfig(
        source_dir=source_dir,
        build_type=args.build_type or build_cfg.get("type", "Release"),
        generator="Unix Makefiles" if args.no_ninja else build_cfg.get("generator", "Ninja"),
        extensions=args.extensions or ext_cfg.get("extra", []),
        skip_extensions=args.skip_extensions or ext_cfg.get("skip", []),
        use_ccache=not args.no_ccache and env_cfg.get("use_ccache", True),
        use_ninja=not args.no_ninja and env_cfg.get("use_ninja", True),
        unity_build=not args.no_unity and build_cfg.get("unity_build", True),
        parallel_jobs=args.jobs or build_cfg.get("parallel_jobs", 0),
        run_tests=not args.no_tests and test_cfg.get("run_after_build", True),
        test_suite=args.test_suite or test_cfg.get("test_suite", "fast"),
        cmake_variables=cmake_variables,
        install_deps=args.install_deps or env_cfg.get("install_dependencies", False),
        git_url=args.git_url or source_cfg.get("git_url", "https://github.com/duckdb/duckdb.git"),
        git_ref=args.git_ref or source_cfg.get("git_ref", "main"),
    )

    # Clone source if needed
    if not config.source_dir.exists():
        clone_source(config.git_url, config.git_ref, config.source_dir)

    # Run pipeline
    pipeline = BuildPipeline(config)
    results = pipeline.run()

    # Return non-zero if any step failed
    if any(not r.success for r in results):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
