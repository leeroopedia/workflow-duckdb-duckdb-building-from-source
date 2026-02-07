#!/usr/bin/env python3
"""
Check that the build environment has all required tools.

Usage:
    python scripts/check_environment.py
    python scripts/check_environment.py --install
    python scripts/check_environment.py --help
"""

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.environment.setup import EnvironmentSetup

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
        "--install",
        action="store_true",
        help="Attempt to install missing packages automatically",
    )
    parser.add_argument(
        "--no-ninja",
        action="store_true",
        help="Skip Ninja check",
    )
    parser.add_argument(
        "--no-ccache",
        action="store_true",
        help="Skip ccache check",
    )
    args = parser.parse_args()

    setup = EnvironmentSetup(
        use_ccache=not args.no_ccache,
        use_ninja=not args.no_ninja,
        install_missing=args.install,
    )

    try:
        results = setup.check_environment()
        print()
        print(setup.get_environment_summary())
        print()

        all_ok = all(results.values())
        if all_ok:
            print("All build tools are available.")
            return 0
        else:
            missing = [k for k, v in results.items() if not v]
            print(f"Missing tools: {', '.join(missing)}")
            return 1

    except EnvironmentError as e:
        logger.error("%s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
