"""
Environment setup for DuckDB build dependencies.

Detects the host platform and installs required build tools: CMake, a C++11
compiler, Python 3, and optional accelerators (Ninja, ccache).

Reference: scripts/setup_ubuntu1804.sh in the DuckDB source tree.
"""

import logging
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# Minimum required packages for Ubuntu/Debian builds
UBUNTU_PACKAGES = [
    "build-essential",
    "cmake",
    "ninja-build",
    "ccache",
    "python3",
    "python3-dev",
    "libssl-dev",
    "git",
    "wget",
    "zip",
    "unzip",
    "pkg-config",
]

# Minimum required packages for Fedora/RHEL builds
FEDORA_PACKAGES = [
    "gcc",
    "gcc-c++",
    "cmake",
    "ninja-build",
    "ccache",
    "python3",
    "python3-devel",
    "openssl-devel",
    "git",
    "wget",
    "zip",
    "unzip",
]

# Minimum required packages for macOS builds (Homebrew)
MACOS_PACKAGES = [
    "cmake",
    "ninja",
    "ccache",
    "python3",
]


@dataclass
class ToolVersions:
    """Detected versions of build tools."""

    cmake: Optional[str] = None
    compiler: Optional[str] = None
    compiler_name: Optional[str] = None
    python: Optional[str] = None
    ninja: Optional[str] = None
    ccache: Optional[str] = None
    git: Optional[str] = None


@dataclass
class EnvironmentSetup:
    """
    Manages build environment setup and validation.

    Detects installed tools, checks version requirements, and optionally
    installs missing dependencies.

    Args:
        use_ccache: Whether to look for and use ccache.
        use_ninja: Whether to look for and use Ninja.
        install_missing: Whether to install missing packages automatically.

    Example:
        >>> setup = EnvironmentSetup(use_ccache=True, use_ninja=True)
        >>> setup.check_environment()
        >>> print(setup.tool_versions.cmake)
        '3.21.3'
    """

    use_ccache: bool = True
    use_ninja: bool = True
    install_missing: bool = False
    tool_versions: ToolVersions = field(default_factory=ToolVersions)

    def check_environment(self) -> Dict[str, bool]:
        """
        Check that all required build tools are available.

        Returns:
            Dictionary mapping tool names to availability status.

        Raises:
            EnvironmentError: If a critical tool (cmake, C++ compiler) is missing
                and install_missing is False.
        """
        results: Dict[str, bool] = {}

        # Check CMake
        results["cmake"] = self._check_cmake()

        # Check C++ compiler
        results["compiler"] = self._check_compiler()

        # Check Python 3
        results["python3"] = self._check_python()

        # Check Git
        results["git"] = self._check_git()

        # Optional: Ninja
        if self.use_ninja:
            results["ninja"] = self._check_ninja()

        # Optional: ccache
        if self.use_ccache:
            results["ccache"] = self._check_ccache()

        # Report results
        for tool, available in results.items():
            if available:
                logger.info("  %-10s: available", tool)
            else:
                logger.warning("  %-10s: NOT FOUND", tool)

        # Check critical tools
        critical = ["cmake", "compiler", "python3", "git"]
        missing_critical = [t for t in critical if not results.get(t, False)]
        if missing_critical:
            if self.install_missing:
                logger.info("Attempting to install missing tools: %s", missing_critical)
                self._install_packages()
                return self.check_environment()
            else:
                raise EnvironmentError(
                    f"Missing critical build tools: {', '.join(missing_critical)}. "
                    "Install them manually or set install_missing=True."
                )

        return results

    def get_environment_summary(self) -> str:
        """Return a human-readable summary of the build environment."""
        lines = [
            "Build Environment Summary",
            "=" * 40,
            f"  Platform:  {platform.system()} {platform.machine()}",
            f"  CMake:     {self.tool_versions.cmake or 'not found'}",
            f"  Compiler:  {self.tool_versions.compiler_name or 'not found'}"
            f" {self.tool_versions.compiler or ''}",
            f"  Python:    {self.tool_versions.python or 'not found'}",
            f"  Git:       {self.tool_versions.git or 'not found'}",
            f"  Ninja:     {self.tool_versions.ninja or 'not found'}",
            f"  ccache:    {self.tool_versions.ccache or 'not found'}",
        ]
        return "\n".join(lines)

    def _run_version_cmd(self, args: List[str]) -> Optional[str]:
        """Run a command and return its stdout, or None on failure."""
        try:
            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.stdout.strip() if result.returncode == 0 else None
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None

    def _extract_version(self, output: Optional[str]) -> Optional[str]:
        """Extract a version number (X.Y.Z) from command output."""
        if not output:
            return None
        import re

        match = re.search(r"(\d+\.\d+(?:\.\d+)?)", output)
        return match.group(1) if match else None

    def _check_cmake(self) -> bool:
        output = self._run_version_cmd(["cmake", "--version"])
        self.tool_versions.cmake = self._extract_version(output)
        return self.tool_versions.cmake is not None

    def _check_compiler(self) -> bool:
        # Try g++ first, then clang++
        for compiler_name, cmd in [("g++", "g++"), ("clang++", "clang++")]:
            output = self._run_version_cmd([cmd, "--version"])
            version = self._extract_version(output)
            if version:
                self.tool_versions.compiler = version
                self.tool_versions.compiler_name = compiler_name
                return True
        return False

    def _check_python(self) -> bool:
        output = self._run_version_cmd(["python3", "--version"])
        self.tool_versions.python = self._extract_version(output)
        return self.tool_versions.python is not None

    def _check_git(self) -> bool:
        output = self._run_version_cmd(["git", "--version"])
        self.tool_versions.git = self._extract_version(output)
        return self.tool_versions.git is not None

    def _check_ninja(self) -> bool:
        output = self._run_version_cmd(["ninja", "--version"])
        self.tool_versions.ninja = self._extract_version(output)
        return self.tool_versions.ninja is not None

    def _check_ccache(self) -> bool:
        output = self._run_version_cmd(["ccache", "--version"])
        self.tool_versions.ccache = self._extract_version(output)
        return self.tool_versions.ccache is not None

    def _detect_package_manager(self) -> Optional[str]:
        """Detect the system package manager."""
        if platform.system() == "Darwin":
            return "brew" if shutil.which("brew") else None
        elif platform.system() == "Linux":
            if shutil.which("apt-get"):
                return "apt-get"
            elif shutil.which("dnf"):
                return "dnf"
            elif shutil.which("yum"):
                return "yum"
        return None

    def _install_packages(self) -> None:
        """Install required build packages using the system package manager."""
        pkg_manager = self._detect_package_manager()
        if not pkg_manager:
            raise EnvironmentError(
                "Cannot detect package manager. Install dependencies manually."
            )

        logger.info("Installing build dependencies via %s...", pkg_manager)

        if pkg_manager == "apt-get":
            packages = UBUNTU_PACKAGES
            cmds = [
                ["sudo", "apt-get", "update", "-y", "-qq"],
                ["sudo", "apt-get", "install", "-y", "-qq"] + packages,
            ]
        elif pkg_manager in ("dnf", "yum"):
            packages = FEDORA_PACKAGES
            cmds = [["sudo", pkg_manager, "install", "-y"] + packages]
        elif pkg_manager == "brew":
            packages = MACOS_PACKAGES
            cmds = [["brew", "install"] + packages]
        else:
            raise EnvironmentError(f"Unsupported package manager: {pkg_manager}")

        for cmd in cmds:
            logger.info("Running: %s", " ".join(cmd))
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error("Package install failed: %s", result.stderr)
                raise EnvironmentError(
                    f"Failed to install packages: {result.stderr}"
                )

        logger.info("Package installation complete.")
