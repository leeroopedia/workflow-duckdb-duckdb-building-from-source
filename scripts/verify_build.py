#!/usr/bin/env python3
"""
Verify a DuckDB build by running the unit test suite.

Usage:
    python scripts/verify_build.py ./duckdb-source/build/release
    python scripts/verify_build.py ./duckdb-source/build/debug --suite all
    python scripts/verify_build.py ./path/to/build --filter "[parser]"
    python scripts/verify_build.py --help
"""

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.verification.verifier import BuildVerifier

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-5s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "build_dir",
        type=Path,
        help="Path to the DuckDB build directory",
    )
    parser.add_argument(
        "--suite",
        choices=["fast", "all"],
        default="fast",
        help="Test suite to run (default: fast)",
    )
    parser.add_argument(
        "--filter",
        type=str,
        help="Run only tests matching this filter pattern",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=0,
        help="Timeout in seconds (0 = suite default)",
    )
    args = parser.parse_args()

    verifier = BuildVerifier(build_dir=args.build_dir)

    if not verifier.check_test_binary():
        logger.error(
            "Test binary not found in %s. Build DuckDB first.", args.build_dir
        )
        return 1

    if args.filter:
        timeout = args.timeout or 600
        result = verifier.run_specific_tests(args.filter, timeout=timeout)
    elif args.suite == "all":
        timeout = args.timeout or 7200
        result = verifier.run_all_tests(timeout=timeout)
    else:
        timeout = args.timeout or 300
        result = verifier.run_fast_tests(timeout=timeout)

    if result.success:
        print(f"\nTests PASSED ({result.test_suite}, {result.duration_seconds:.1f}s)")
        if result.total_tests > 0:
            print(f"  {result.passed}/{result.total_tests} test cases passed")
        return 0
    else:
        print(f"\nTests FAILED ({result.test_suite}, {result.duration_seconds:.1f}s)")
        if result.error:
            print(f"  Error: {result.error[:500]}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
