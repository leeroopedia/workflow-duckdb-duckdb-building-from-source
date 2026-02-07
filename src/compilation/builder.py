"""
DuckDB compilation orchestrator.

Manages the multi-stage compilation process: third-party dependencies,
core library, and final executables (CLI shell, test runner, benchmark runner).

Reference: CMakeLists.txt L778-847, src/CMakeLists.txt,
tools/CMakeLists.txt, test/CMakeLists.txt, benchmark/CMakeLists.txt
in the DuckDB source tree.
"""

import logging
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# Third-party libraries compiled as static libraries
THIRD_PARTY_LIBS = [
    "fastpforlib",
    "fmt",
    "fsst",
    "hyperloglog",
    "libpg_query",
    "mbedtls",
    "miniz",
    "re2",
    "skiplist",
    "utf8proc",
    "yyjson",
    "zstd",
]

# Expected build artifacts per build type
EXPECTED_ARTIFACTS = {
    "cli": "duckdb",
    "unittest": "test/unittest",
    "benchmark_runner": "benchmark/benchmark_runner",
}


@dataclass
class BuildResult:
    """Result of a build step."""

    success: bool
    step_name: str
    duration_seconds: float = 0.0
    output: str = ""
    error: str = ""
    artifacts: List[str] = field(default_factory=list)


@dataclass
class DuckDBBuilder:
    """
    Orchestrates the DuckDB compilation process.

    After CMake configuration, this class drives the actual compilation
    through cmake --build, monitors progress, and validates output artifacts.

    Args:
        source_dir: Path to the DuckDB source tree.
        build_dir: Path to the configured build directory.
        build_type: The CMake build type (Release, Debug, etc.).
        parallel_jobs: Number of parallel build jobs (0 = auto).

    Example:
        >>> builder = DuckDBBuilder(
        ...     source_dir=Path("./duckdb-source"),
        ...     build_dir=Path("./duckdb-source/build/release"),
        ...     build_type="Release",
        ... )
        >>> result = builder.build_all()
    """

    source_dir: Path
    build_dir: Path
    build_type: str = "Release"
    parallel_jobs: int = 0

    def build_all(self) -> BuildResult:
        """
        Run the full build (third-party deps, core library, executables).

        This invokes `cmake --build` which handles the dependency ordering
        defined in CMakeLists.txt automatically.

        Returns:
            BuildResult with success status and artifact paths.
        """
        import time

        start = time.time()
        logger.info("Starting full DuckDB build (%s)...", self.build_type)

        cmd = self._get_build_command()
        logger.info("Build command: %s", " ".join(cmd))

        env = self._get_build_env()

        result = subprocess.run(
            cmd,
            cwd=self.build_dir,
            env=env,
            capture_output=True,
            text=True,
        )

        duration = time.time() - start
        artifacts = self._find_artifacts()

        build_result = BuildResult(
            success=result.returncode == 0,
            step_name="build_all",
            duration_seconds=duration,
            output=result.stdout,
            error=result.stderr,
            artifacts=artifacts,
        )

        if build_result.success:
            logger.info(
                "Build completed in %.1f seconds. Artifacts: %s",
                duration,
                ", ".join(artifacts) if artifacts else "none found",
            )
        else:
            logger.error("Build failed after %.1f seconds.", duration)
            logger.error("stderr: %s", result.stderr[-2000:] if result.stderr else "")

        return build_result

    def build_target(self, target: str) -> BuildResult:
        """
        Build a specific CMake target.

        Args:
            target: CMake target name (e.g., 'duckdb', 'unittest').

        Returns:
            BuildResult for the target build.
        """
        import time

        start = time.time()
        logger.info("Building target: %s", target)

        cmd = self._get_build_command(target=target)
        env = self._get_build_env()

        result = subprocess.run(
            cmd,
            cwd=self.build_dir,
            env=env,
            capture_output=True,
            text=True,
        )

        duration = time.time() - start

        return BuildResult(
            success=result.returncode == 0,
            step_name=f"build_{target}",
            duration_seconds=duration,
            output=result.stdout,
            error=result.stderr,
        )

    def _get_build_command(self, target: Optional[str] = None) -> List[str]:
        """Construct the cmake --build command."""
        cmd = [
            "cmake",
            "--build",
            str(self.build_dir),
            "--config",
            self.build_type,
        ]

        if target:
            cmd.extend(["--target", target])

        if self.parallel_jobs > 0:
            cmd.extend(["-j", str(self.parallel_jobs)])

        return cmd

    def _get_build_env(self) -> Dict[str, str]:
        """Get the environment for the build process."""
        env = os.environ.copy()
        if self.parallel_jobs > 0:
            env["CMAKE_BUILD_PARALLEL_LEVEL"] = str(self.parallel_jobs)
        return env

    def _find_artifacts(self) -> List[str]:
        """Find built artifacts in the build directory."""
        artifacts = []
        for name, rel_path in EXPECTED_ARTIFACTS.items():
            artifact_path = self.build_dir / rel_path
            if artifact_path.exists():
                artifacts.append(str(artifact_path))
                logger.debug("Found artifact: %s -> %s", name, artifact_path)
        return artifacts

    def get_third_party_libs(self) -> List[str]:
        """
        List the third-party libraries that will be compiled.

        Returns:
            List of third-party library names.
        """
        return list(THIRD_PARTY_LIBS)

    def check_build_prerequisites(self) -> bool:
        """
        Verify the build directory has been configured by CMake.

        Returns:
            True if CMakeCache.txt exists in the build directory.
        """
        cache_file = self.build_dir / "CMakeCache.txt"
        if not cache_file.exists():
            logger.error(
                "CMakeCache.txt not found in %s. Run CMake configuration first.",
                self.build_dir,
            )
            return False
        return True
