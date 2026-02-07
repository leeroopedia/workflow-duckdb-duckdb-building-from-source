"""
Extension configuration for DuckDB builds.

Manages which extensions are included in the build, supporting both in-tree
extensions (bundled in the DuckDB repo) and out-of-tree extensions fetched
from external Git repositories.

Reference: extension/extension_config.cmake and
extension/extension_build_tools.cmake in the DuckDB source tree.
"""

import logging
import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# Extensions that are always included in default DuckDB builds
DEFAULT_EXTENSIONS = ["core_functions", "parquet"]


@dataclass
class ExtensionConfig:
    """
    Configuration for a single DuckDB extension.

    Args:
        name: Extension name (e.g., 'parquet', 'json', 'httpfs').
        source_dir: Path to local extension source (for in-tree extensions).
        git_url: Git URL for out-of-tree extensions.
        git_tag: Git ref to checkout for out-of-tree extensions.
        dont_link: If True, build as loadable-only (not statically linked).
        load_tests: If True, include extension's test directory.
        linked_libs: Additional libraries to link.
    """

    name: str
    source_dir: Optional[str] = None
    git_url: Optional[str] = None
    git_tag: Optional[str] = None
    dont_link: bool = False
    load_tests: bool = False
    linked_libs: List[str] = field(default_factory=list)


@dataclass
class ExtensionConfigurator:
    """
    Manages DuckDB extension selection and configuration.

    Reads the extension configuration and produces the CMake variables
    needed to build the requested extensions.

    Args:
        source_dir: Path to the DuckDB source tree.
        extra_extensions: Additional extensions to include.
        skip_extensions: Extensions to exclude from the build.
        enable_jemalloc: Whether to include jemalloc (Linux x86_64 only).

    Example:
        >>> config = ExtensionConfigurator(
        ...     source_dir=Path("./duckdb-source"),
        ...     extra_extensions=["json", "httpfs"],
        ... )
        >>> cmake_vars = config.get_cmake_variables()
    """

    source_dir: Path
    extra_extensions: List[str] = field(default_factory=list)
    skip_extensions: List[str] = field(default_factory=list)
    enable_jemalloc: bool = True
    _extensions: Dict[str, ExtensionConfig] = field(
        default_factory=dict, init=False
    )

    def configure(self) -> List[ExtensionConfig]:
        """
        Determine the final list of extensions to build.

        Loads defaults, applies extras and skips, and handles
        platform-specific extensions like jemalloc.

        Returns:
            List of ExtensionConfig objects for the build.
        """
        self._extensions.clear()

        # Load default extensions
        for ext_name in DEFAULT_EXTENSIONS:
            self._extensions[ext_name] = ExtensionConfig(name=ext_name)
        logger.info(
            "Default extensions: %s", ", ".join(DEFAULT_EXTENSIONS)
        )

        # Add jemalloc on Linux x86_64
        if self.enable_jemalloc and self._should_use_jemalloc():
            self._extensions["jemalloc"] = ExtensionConfig(name="jemalloc")
            logger.info("jemalloc enabled (Linux x86_64 detected)")

        # Add extra extensions
        for ext_name in self.extra_extensions:
            if ext_name not in self._extensions:
                self._extensions[ext_name] = ExtensionConfig(name=ext_name)
                logger.info("Added extension: %s", ext_name)

        # Remove skipped extensions
        for ext_name in self.skip_extensions:
            if ext_name in self._extensions:
                del self._extensions[ext_name]
                logger.info("Skipped extension: %s", ext_name)

        final = list(self._extensions.values())
        logger.info(
            "Final extension list (%d): %s",
            len(final),
            ", ".join(e.name for e in final),
        )
        return final

    def get_cmake_variables(self) -> Dict[str, str]:
        """
        Generate CMake variables for extension configuration.

        Returns:
            Dictionary of CMake variable names to values.
        """
        extensions = self.configure()
        variables: Dict[str, str] = {}

        ext_names = ";".join(e.name for e in extensions)
        if self.skip_extensions:
            variables["SKIP_EXTENSIONS"] = ";".join(self.skip_extensions)
        if self.extra_extensions:
            variables["BUILD_EXTENSIONS"] = ";".join(
                e.name for e in extensions
                if e.name not in DEFAULT_EXTENSIONS
            )

        return variables

    def get_extension_config_cmake(self) -> str:
        """
        Generate the contents for extension_config_local.cmake.

        This file is loaded by the DuckDB CMake build system and can be used
        to customize extensions without modifying the main config file.

        Returns:
            CMake configuration content as a string.
        """
        lines = [
            "# Auto-generated extension configuration",
            "# Created by workflow-duckdb-duckdb-building-from-source",
            "",
        ]

        extensions = self.configure()
        for ext in extensions:
            if ext.name in DEFAULT_EXTENSIONS:
                continue  # Already in the base config

            parts = [f"duckdb_extension_load({ext.name}"]
            if ext.dont_link:
                parts.append(" DONT_LINK")
            if ext.load_tests:
                parts.append(" LOAD_TESTS")
            if ext.source_dir:
                parts.append(f' SOURCE_DIR "{ext.source_dir}"')
            if ext.git_url:
                parts.append(f' GIT_URL "{ext.git_url}"')
            if ext.git_tag:
                parts.append(f' GIT_TAG "{ext.git_tag}"')
            parts.append(")")
            lines.append("".join(parts))

        return "\n".join(lines) + "\n"

    def write_local_config(self) -> Path:
        """
        Write extension_config_local.cmake to the source tree.

        Returns:
            Path to the written file.
        """
        config_path = self.source_dir / "extension" / "extension_config_local.cmake"
        content = self.get_extension_config_cmake()
        config_path.write_text(content)
        logger.info("Wrote extension config to %s", config_path)
        return config_path

    @staticmethod
    def _should_use_jemalloc() -> bool:
        """Check if jemalloc should be used (Linux x86_64 only)."""
        return (
            platform.system() == "Linux"
            and platform.machine() in ("x86_64", "AMD64")
        )
