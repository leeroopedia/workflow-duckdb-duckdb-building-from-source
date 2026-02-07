"""Tests for the environment setup module."""

import unittest
from unittest.mock import patch

from src.environment.setup import EnvironmentSetup, ToolVersions


class TestEnvironmentSetup(unittest.TestCase):
    """Test cases for EnvironmentSetup."""

    def test_extract_version_valid(self) -> None:
        setup = EnvironmentSetup()
        assert setup._extract_version("cmake version 3.21.3") == "3.21.3"
        assert setup._extract_version("g++ (Ubuntu 11.4.0) 11.4.0") == "11.4.0"
        assert setup._extract_version("Python 3.10.12") == "3.10.12"

    def test_extract_version_none(self) -> None:
        setup = EnvironmentSetup()
        assert setup._extract_version(None) is None
        assert setup._extract_version("") is None
        assert setup._extract_version("no version here") is None

    def test_tool_versions_defaults(self) -> None:
        versions = ToolVersions()
        assert versions.cmake is None
        assert versions.compiler is None
        assert versions.ninja is None
        assert versions.ccache is None

    def test_environment_summary_format(self) -> None:
        setup = EnvironmentSetup()
        setup.tool_versions.cmake = "3.21.3"
        setup.tool_versions.compiler = "11.4.0"
        setup.tool_versions.compiler_name = "g++"
        summary = setup.get_environment_summary()
        assert "3.21.3" in summary
        assert "g++" in summary


class TestExtensionConfigurator(unittest.TestCase):
    """Test cases for ExtensionConfigurator."""

    def test_default_extensions(self) -> None:
        from src.extensions.configurator import ExtensionConfigurator
        from pathlib import Path

        config = ExtensionConfigurator(source_dir=Path("/tmp"))
        extensions = config.configure()
        ext_names = [e.name for e in extensions]
        assert "core_functions" in ext_names
        assert "parquet" in ext_names

    def test_extra_extensions(self) -> None:
        from src.extensions.configurator import ExtensionConfigurator
        from pathlib import Path

        config = ExtensionConfigurator(
            source_dir=Path("/tmp"),
            extra_extensions=["json", "httpfs"],
        )
        extensions = config.configure()
        ext_names = [e.name for e in extensions]
        assert "json" in ext_names
        assert "httpfs" in ext_names

    def test_skip_extensions(self) -> None:
        from src.extensions.configurator import ExtensionConfigurator
        from pathlib import Path

        config = ExtensionConfigurator(
            source_dir=Path("/tmp"),
            skip_extensions=["parquet"],
        )
        extensions = config.configure()
        ext_names = [e.name for e in extensions]
        assert "parquet" not in ext_names
        assert "core_functions" in ext_names


class TestCMakeConfigurator(unittest.TestCase):
    """Test cases for CMakeConfigurator."""

    def test_valid_build_types(self) -> None:
        from src.cmake_config.configurator import CMakeConfigurator
        from pathlib import Path

        for bt in ["Release", "Debug", "RelWithDebInfo", "RelAssert"]:
            config = CMakeConfigurator(source_dir=Path("/tmp"), build_type=bt)
            assert config.build_type == bt

    def test_invalid_build_type(self) -> None:
        from src.cmake_config.configurator import CMakeConfigurator
        from pathlib import Path

        with self.assertRaises(ValueError):
            CMakeConfigurator(source_dir=Path("/tmp"), build_type="Invalid")

    def test_cmake_command_release(self) -> None:
        from src.cmake_config.configurator import CMakeConfigurator
        from pathlib import Path

        config = CMakeConfigurator(
            source_dir=Path("/tmp/duckdb"),
            build_type="Release",
            generator="Ninja",
        )
        cmd = config.get_cmake_command()
        assert "cmake" in cmd
        assert "-G" in cmd
        assert "Ninja" in cmd
        assert "-DCMAKE_BUILD_TYPE=Release" in cmd

    def test_cmake_command_debug_no_unity(self) -> None:
        from src.cmake_config.configurator import CMakeConfigurator
        from pathlib import Path

        config = CMakeConfigurator(
            source_dir=Path("/tmp/duckdb"),
            build_type="Debug",
            generator="Unix Makefiles",
            unity_build=False,
        )
        cmd = config.get_cmake_command()
        assert "-DDISABLE_UNITY=1" in cmd
        assert "-DCMAKE_BUILD_TYPE=Debug" in cmd

    def test_resolved_build_dir(self) -> None:
        from src.cmake_config.configurator import CMakeConfigurator
        from pathlib import Path

        config = CMakeConfigurator(
            source_dir=Path("/tmp/duckdb"),
            build_type="Release",
        )
        assert config.resolved_build_dir == Path("/tmp/duckdb/build/release")


if __name__ == "__main__":
    unittest.main()
