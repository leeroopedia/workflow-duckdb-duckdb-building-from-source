"""
CMake configuration for DuckDB builds.

Generates and executes the CMake configuration command that creates
the build system files (Makefiles or Ninja files) in the build directory.

Reference: CMakeLists.txt (root) and Makefile targets in the DuckDB source tree.
"""

import logging
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# Valid CMake build types for DuckDB
VALID_BUILD_TYPES = {"Release", "Debug", "RelWithDebInfo", "RelAssert"}

# Valid CMake generators
VALID_GENERATORS = {"Ninja", "Unix Makefiles"}


@dataclass
class CMakeConfigurator:
    """
    Configures the CMake build system for DuckDB.

    Constructs the cmake invocation with the correct build type, generator,
    compiler flags, and DuckDB-specific options.

    Args:
        source_dir: Path to the DuckDB source tree.
        build_type: CMake build type (Release, Debug, etc.).
        generator: Build system generator (Ninja or Unix Makefiles).
        build_dir: Where to place the build output (relative to source_dir).
        unity_build: Enable unity builds for faster compilation.
        parallel_jobs: Number of parallel build jobs (0 = auto).
        cmake_variables: Extra CMake variables to pass via -D flags.

    Example:
        >>> config = CMakeConfigurator(
        ...     source_dir=Path("./duckdb-source"),
        ...     build_type="Release",
        ...     generator="Ninja",
        ... )
        >>> config.configure()
    """

    source_dir: Path
    build_type: str = "Release"
    generator: str = "Ninja"
    build_dir: Optional[str] = None
    unity_build: bool = True
    parallel_jobs: int = 0
    cmake_variables: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.build_type not in VALID_BUILD_TYPES:
            raise ValueError(
                f"Invalid build type '{self.build_type}'. "
                f"Must be one of: {', '.join(VALID_BUILD_TYPES)}"
            )
        if self.generator not in VALID_GENERATORS:
            raise ValueError(
                f"Invalid generator '{self.generator}'. "
                f"Must be one of: {', '.join(VALID_GENERATORS)}"
            )

    @property
    def resolved_build_dir(self) -> Path:
        """Resolve the build directory path."""
        if self.build_dir:
            return self.source_dir / self.build_dir
        return self.source_dir / "build" / self.build_type.lower()

    def get_cmake_command(self) -> List[str]:
        """
        Build the cmake configuration command.

        Returns:
            List of command-line arguments for cmake.
        """
        cmd = ["cmake"]

        # Generator
        cmd.extend(["-G", self.generator])

        # Build type
        cmd.extend([f"-DCMAKE_BUILD_TYPE={self.build_type}"])

        # Unity build
        if not self.unity_build:
            cmd.append("-DDISABLE_UNITY=1")

        # Force colored output if Ninja
        if self.generator == "Ninja":
            cmd.append("-DFORCE_COLORED_OUTPUT=1")

        # Extra CMake variables
        for key, value in self.cmake_variables.items():
            cmd.append(f"-D{key}={value}")

        # Source directory (relative from build dir)
        cmd.append(str(self.source_dir.resolve()))

        return cmd

    def configure(self) -> subprocess.CompletedProcess:
        """
        Run cmake to configure the build.

        Creates the build directory and invokes cmake with the
        appropriate arguments.

        Returns:
            CompletedProcess from the cmake invocation.

        Raises:
            subprocess.CalledProcessError: If cmake configuration fails.
        """
        build_dir = self.resolved_build_dir
        build_dir.mkdir(parents=True, exist_ok=True)

        cmd = self.get_cmake_command()
        logger.info("CMake configuration command:")
        logger.info("  %s", " ".join(cmd))
        logger.info("Build directory: %s", build_dir)

        env = os.environ.copy()
        if self.parallel_jobs > 0:
            env["CMAKE_BUILD_PARALLEL_LEVEL"] = str(self.parallel_jobs)

        result = subprocess.run(
            cmd,
            cwd=build_dir,
            env=env,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            logger.error("CMake configuration failed:")
            logger.error("%s", result.stderr)
            result.check_returncode()

        logger.info("CMake configuration succeeded.")
        return result

    def get_build_command(self) -> List[str]:
        """
        Build the cmake build command.

        Returns:
            List of command-line arguments for the build step.
        """
        cmd = [
            "cmake",
            "--build",
            str(self.resolved_build_dir),
            "--config",
            self.build_type,
        ]

        if self.parallel_jobs > 0:
            cmd.extend(["-j", str(self.parallel_jobs)])

        return cmd
