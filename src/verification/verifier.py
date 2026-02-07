"""
Build verification for DuckDB.

Runs the unit test suite to confirm the build produces correct results.
Supports both fast tests (~1 minute) and the full test suite (~1 hour).

Reference: Makefile L393-407, test/unittest.cpp in the DuckDB source tree.
"""

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class TestResult:
    """Result of a test run."""

    success: bool
    test_suite: str
    total_tests: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    duration_seconds: float = 0.0
    output: str = ""
    error: str = ""


@dataclass
class BuildVerifier:
    """
    Verifies a DuckDB build by running the unit test suite.

    DuckDB uses a Catch2-like testing framework with both C++ tests
    and SQL logic tests (.test files).

    Args:
        build_dir: Path to the build directory containing test executables.
        build_type: Build type (affects test executable path).

    Example:
        >>> verifier = BuildVerifier(
        ...     build_dir=Path("./duckdb-source/build/release"),
        ... )
        >>> result = verifier.run_fast_tests()
        >>> print(f"Tests passed: {result.success}")
    """

    build_dir: Path
    build_type: str = "Release"

    @property
    def unittest_binary(self) -> Path:
        """Path to the unittest executable."""
        return self.build_dir / "test" / "unittest"

    def run_fast_tests(self, timeout: int = 300) -> TestResult:
        """
        Run the fast unit test suite (~1 minute).

        Equivalent to `make unit` / running the unittest binary with
        default filters.

        Args:
            timeout: Maximum seconds to wait for tests to complete.

        Returns:
            TestResult with pass/fail status.
        """
        return self._run_tests(
            test_suite="fast",
            args=[],
            timeout=timeout,
        )

    def run_all_tests(self, timeout: int = 7200) -> TestResult:
        """
        Run the complete unit test suite (~1 hour).

        Equivalent to `make allunit` / running the unittest binary
        with the "*" filter to include all tests.

        Args:
            timeout: Maximum seconds to wait for tests to complete.

        Returns:
            TestResult with pass/fail status.
        """
        return self._run_tests(
            test_suite="all",
            args=["*"],
            timeout=timeout,
        )

    def run_specific_tests(
        self,
        filter_pattern: str,
        timeout: int = 600,
    ) -> TestResult:
        """
        Run tests matching a specific filter pattern.

        Args:
            filter_pattern: Catch2 test filter (e.g., "[parser]").
            timeout: Maximum seconds to wait.

        Returns:
            TestResult with pass/fail status.
        """
        return self._run_tests(
            test_suite=f"filtered({filter_pattern})",
            args=[filter_pattern],
            timeout=timeout,
        )

    def check_test_binary(self) -> bool:
        """
        Verify the test binary exists and is executable.

        Returns:
            True if the unittest binary is present.
        """
        binary = self.unittest_binary
        if not binary.exists():
            logger.error("Test binary not found: %s", binary)
            return False
        if not binary.stat().st_mode & 0o111:
            logger.error("Test binary is not executable: %s", binary)
            return False
        logger.info("Test binary found: %s", binary)
        return True

    def _run_tests(
        self,
        test_suite: str,
        args: list,
        timeout: int,
    ) -> TestResult:
        """Run the test binary with given arguments."""
        import time

        binary = self.unittest_binary
        if not binary.exists():
            return TestResult(
                success=False,
                test_suite=test_suite,
                error=f"Test binary not found: {binary}",
            )

        cmd = [str(binary)] + args
        logger.info("Running %s tests: %s", test_suite, " ".join(cmd))

        start = time.time()
        try:
            result = subprocess.run(
                cmd,
                cwd=self.build_dir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            duration = time.time() - start

            test_result = TestResult(
                success=result.returncode == 0,
                test_suite=test_suite,
                duration_seconds=duration,
                output=result.stdout,
                error=result.stderr,
            )

            # Parse test counts from output if available
            self._parse_test_output(test_result)

            if test_result.success:
                logger.info(
                    "Tests passed (%s suite, %.1fs)",
                    test_suite,
                    duration,
                )
            else:
                logger.error(
                    "Tests failed (%s suite, %.1fs)",
                    test_suite,
                    duration,
                )

            return test_result

        except subprocess.TimeoutExpired:
            duration = time.time() - start
            logger.error(
                "Tests timed out after %d seconds (%s suite)",
                timeout,
                test_suite,
            )
            return TestResult(
                success=False,
                test_suite=test_suite,
                duration_seconds=duration,
                error=f"Test execution timed out after {timeout}s",
            )

    @staticmethod
    def _parse_test_output(result: TestResult) -> None:
        """Parse Catch2-style test output for counts."""
        import re

        output = result.output
        # Look for patterns like "X test cases - Y passed, Z failed"
        match = re.search(
            r"(\d+)\s+test\s+cases?\s*[-:]\s*(\d+)\s+passed",
            output,
        )
        if match:
            result.total_tests = int(match.group(1))
            result.passed = int(match.group(2))

        fail_match = re.search(r"(\d+)\s+failed", output)
        if fail_match:
            result.failed = int(fail_match.group(1))
