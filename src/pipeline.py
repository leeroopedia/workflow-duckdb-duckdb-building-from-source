"""
DuckDB build pipeline orchestrator.

Ties together the 7 build steps into a single, configurable pipeline
that can be run end-to-end or step-by-step.
"""

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.cmake_config.configurator import CMakeConfigurator
from src.compilation.builder import BuildResult, DuckDBBuilder
from src.environment.setup import EnvironmentSetup
from src.extensions.configurator import ExtensionConfigurator
from src.verification.verifier import BuildVerifier, TestResult

logger = logging.getLogger(__name__)


@dataclass
class PipelineConfig:
    """
    Full configuration for the DuckDB build pipeline.

    Args:
        source_dir: Path to (or where to clone) the DuckDB source.
        build_type: CMake build type.
        generator: CMake generator.
        extensions: Extra extensions to include.
        skip_extensions: Extensions to exclude.
        use_ccache: Whether to use ccache.
        use_ninja: Whether to use Ninja.
        unity_build: Whether to use unity builds.
        parallel_jobs: Number of parallel build jobs.
        run_tests: Whether to run tests after building.
        test_suite: Which test suite to run ("fast" or "all").
        cmake_variables: Additional CMake variables.
        install_deps: Whether to install missing system packages.
        git_url: Git URL for DuckDB source.
        git_ref: Git ref to check out.
    """

    source_dir: Path = Path("./duckdb-source")
    build_type: str = "Release"
    generator: str = "Ninja"
    extensions: List[str] = field(default_factory=list)
    skip_extensions: List[str] = field(default_factory=list)
    use_ccache: bool = True
    use_ninja: bool = True
    unity_build: bool = True
    parallel_jobs: int = 0
    run_tests: bool = True
    test_suite: str = "fast"
    cmake_variables: Dict[str, str] = field(default_factory=dict)
    install_deps: bool = False
    git_url: str = "https://github.com/duckdb/duckdb.git"
    git_ref: str = "main"


@dataclass
class StepResult:
    """Result of a pipeline step."""

    step_number: int
    step_name: str
    success: bool
    duration_seconds: float
    details: str = ""


class BuildPipeline:
    """
    Orchestrates the complete DuckDB build pipeline.

    The pipeline executes 7 steps in order:
    1. Environment Setup - validate/install build tools
    2. Configure Extensions - determine which extensions to build
    3. CMake Configuration - generate build system files
    4. Compile Third-Party Dependencies - (handled by cmake --build)
    5. Compile Core Library - (handled by cmake --build)
    6. Build Executables - (handled by cmake --build)
    7. Verify Build - run unit tests

    Steps 4-6 are handled together by `cmake --build` since CMake
    manages the dependency ordering internally.

    Args:
        config: Pipeline configuration.

    Example:
        >>> config = PipelineConfig(source_dir=Path("./duckdb-source"))
        >>> pipeline = BuildPipeline(config)
        >>> results = pipeline.run()
    """

    def __init__(self, config: PipelineConfig) -> None:
        self.config = config
        self.results: List[StepResult] = []

    def run(self) -> List[StepResult]:
        """
        Execute the full build pipeline.

        Returns:
            List of StepResult objects for each completed step.

        Raises:
            RuntimeError: If a critical step fails (steps 1-6).
        """
        pipeline_start = time.time()
        logger.info("=" * 60)
        logger.info("DuckDB Build Pipeline")
        logger.info("=" * 60)
        logger.info("Build type:  %s", self.config.build_type)
        logger.info("Generator:   %s", self.config.generator)
        logger.info("Source:      %s", self.config.source_dir)
        logger.info("=" * 60)

        steps = [
            (1, "Environment Setup", self._step_environment_setup),
            (2, "Configure Extensions", self._step_configure_extensions),
            (3, "CMake Configuration", self._step_cmake_configuration),
            (4, "Compile (Third-Party + Core + Executables)", self._step_compile),
            (5, "Verify Build", self._step_verify_build),
        ]

        for step_num, step_name, step_func in steps:
            logger.info("")
            logger.info("-" * 60)
            logger.info("Step %d: %s", step_num, step_name)
            logger.info("-" * 60)

            step_start = time.time()
            try:
                success, details = step_func()
            except Exception as e:
                success = False
                details = str(e)
                logger.exception("Step %d failed with exception", step_num)

            duration = time.time() - step_start
            result = StepResult(
                step_number=step_num,
                step_name=step_name,
                success=success,
                duration_seconds=duration,
                details=details,
            )
            self.results.append(result)

            status = "PASSED" if success else "FAILED"
            logger.info("Step %d %s (%.1fs)", step_num, status, duration)

            # Stop on failure for build steps (not verification)
            if not success and step_num < 5:
                logger.error("Pipeline aborted at step %d.", step_num)
                break

        total_duration = time.time() - pipeline_start
        self._print_summary(total_duration)
        return self.results

    def _step_environment_setup(self) -> tuple:
        """Step 1: Validate build environment."""
        setup = EnvironmentSetup(
            use_ccache=self.config.use_ccache,
            use_ninja=self.config.use_ninja,
            install_missing=self.config.install_deps,
        )
        results = setup.check_environment()
        summary = setup.get_environment_summary()
        logger.info("\n%s", summary)
        return True, summary

    def _step_configure_extensions(self) -> tuple:
        """Step 2: Configure build extensions."""
        configurator = ExtensionConfigurator(
            source_dir=self.config.source_dir,
            extra_extensions=self.config.extensions,
            skip_extensions=self.config.skip_extensions,
        )
        extensions = configurator.configure()

        # Write local config if there are extra extensions
        if self.config.extensions:
            configurator.write_local_config()

        details = f"Configured {len(extensions)} extensions: {', '.join(e.name for e in extensions)}"
        return True, details

    def _step_cmake_configuration(self) -> tuple:
        """Step 3: Run CMake configuration."""
        cmake_vars = dict(self.config.cmake_variables)

        # Add extension-related variables
        ext_config = ExtensionConfigurator(
            source_dir=self.config.source_dir,
            extra_extensions=self.config.extensions,
            skip_extensions=self.config.skip_extensions,
        )
        cmake_vars.update(ext_config.get_cmake_variables())

        configurator = CMakeConfigurator(
            source_dir=self.config.source_dir,
            build_type=self.config.build_type,
            generator=self.config.generator,
            unity_build=self.config.unity_build,
            parallel_jobs=self.config.parallel_jobs,
            cmake_variables=cmake_vars,
        )

        result = configurator.configure()
        details = f"Configured build in {configurator.resolved_build_dir}"
        return result.returncode == 0, details

    def _step_compile(self) -> tuple:
        """Steps 4-6: Compile everything (CMake handles ordering)."""
        cmake_config = CMakeConfigurator(
            source_dir=self.config.source_dir,
            build_type=self.config.build_type,
            generator=self.config.generator,
        )

        builder = DuckDBBuilder(
            source_dir=self.config.source_dir,
            build_dir=cmake_config.resolved_build_dir,
            build_type=self.config.build_type,
            parallel_jobs=self.config.parallel_jobs,
        )

        result = builder.build_all()
        details = (
            f"Build {'succeeded' if result.success else 'failed'} "
            f"in {result.duration_seconds:.1f}s. "
            f"Artifacts: {', '.join(result.artifacts) if result.artifacts else 'none'}"
        )
        return result.success, details

    def _step_verify_build(self) -> tuple:
        """Step 7: Run unit tests to verify the build."""
        if not self.config.run_tests:
            return True, "Test verification skipped (disabled in config)"

        cmake_config = CMakeConfigurator(
            source_dir=self.config.source_dir,
            build_type=self.config.build_type,
            generator=self.config.generator,
        )

        verifier = BuildVerifier(
            build_dir=cmake_config.resolved_build_dir,
            build_type=self.config.build_type,
        )

        if not verifier.check_test_binary():
            return False, "Test binary not found"

        if self.config.test_suite == "all":
            result = verifier.run_all_tests()
        else:
            result = verifier.run_fast_tests()

        details = (
            f"Test suite '{result.test_suite}': "
            f"{'PASSED' if result.success else 'FAILED'} "
            f"({result.duration_seconds:.1f}s)"
        )
        if result.total_tests > 0:
            details += f" - {result.passed}/{result.total_tests} passed"
        return result.success, details

    def _print_summary(self, total_duration: float) -> None:
        """Print a summary of all pipeline steps."""
        logger.info("")
        logger.info("=" * 60)
        logger.info("Pipeline Summary")
        logger.info("=" * 60)
        all_passed = True
        for r in self.results:
            status = "PASS" if r.success else "FAIL"
            logger.info(
                "  [%s] Step %d: %-45s (%.1fs)",
                status,
                r.step_number,
                r.step_name,
                r.duration_seconds,
            )
            if not r.success:
                all_passed = False
        logger.info("-" * 60)
        logger.info(
            "Total: %.1fs - %s",
            total_duration,
            "ALL PASSED" if all_passed else "SOME STEPS FAILED",
        )
        logger.info("=" * 60)
