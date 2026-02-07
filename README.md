# DuckDB: Building From Source

> Automate the end-to-end process of compiling DuckDB from source, producing the core library, CLI shell, test runner, and benchmark runner.

## Overview

### What is this?

A Python-based automation toolkit that orchestrates the complete build process for [DuckDB](https://github.com/duckdb/duckdb), the high-performance analytical database system. Instead of manually running CMake commands, configuring extensions, and verifying builds, this workflow handles all 7 steps automatically with sensible defaults and full customization.

### Why use this?

Building DuckDB from source involves multiple coordinated steps: setting up the environment, configuring extensions, running CMake with the right flags, compiling third-party dependencies, building the core library, linking executables, and verifying the result. Getting any step wrong leads to confusing build failures. This workflow encapsulates the correct sequence and configuration, drawing directly from DuckDB's own build system patterns.

### When to use this?

Use this workflow when you need to:

- Build a custom DuckDB binary with specific extensions enabled or disabled
- Create debug builds with sanitizers for development work
- Set up reproducible build environments across machines
- Automate DuckDB builds in CI/CD pipelines
- Build DuckDB for a specific platform or architecture

**Example use cases:**
- Building a release binary with the `json` and `httpfs` extensions included
- Creating a debug build with address sanitizer for tracking down memory issues
- Setting up a CI pipeline that builds and tests DuckDB on every commit
- Building DuckDB with a custom allocator or compiler flags

---

## Quick Start

### Prerequisites

- Python 3.8+
- CMake 3.5+
- C++11 compiler (GCC, Clang, or MSVC)
- Git
- Optional: [Ninja](https://ninja-build.org/) (faster builds), [ccache](https://ccache.dev/) (faster rebuilds)

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-duckdb-duckdb-building-from-source.git
cd workflow-duckdb-duckdb-building-from-source
pip install -r requirements.txt
```

### Basic Usage

```bash
# Full build pipeline (clones DuckDB, configures, builds, and tests)
python scripts/build.py

# Build a specific version
python scripts/build.py --git-ref v1.1.0

# Debug build
python scripts/build.py --build-type Debug --config config/debug.yaml

# Build with extra extensions
python scripts/build.py --extensions json httpfs fts
```

---

## Project Structure

```
workflow-duckdb-duckdb-building-from-source/
├── README.md
├── requirements.txt
├── .gitignore
├── config/
│   ├── default.yaml              # Default build configuration
│   └── debug.yaml                # Debug build overrides
├── src/
│   ├── __init__.py
│   ├── pipeline.py               # Build pipeline orchestrator
│   ├── environment/
│   │   ├── __init__.py
│   │   └── setup.py              # Build tool detection and installation
│   ├── extensions/
│   │   ├── __init__.py
│   │   └── configurator.py       # Extension selection and CMake config
│   ├── cmake_config/
│   │   ├── __init__.py
│   │   └── configurator.py       # CMake configuration generation
│   ├── compilation/
│   │   ├── __init__.py
│   │   └── builder.py            # Compilation orchestration
│   └── verification/
│       ├── __init__.py
│       └── verifier.py           # Test suite runner
├── scripts/
│   ├── build.py                  # Main entry point - full pipeline
│   ├── check_environment.py      # Standalone environment checker
│   └── verify_build.py           # Standalone build verifier
└── tests/
    ├── __init__.py
    └── test_environment.py       # Unit tests
```

**Why this structure?** The repository follows a build automation/DevOps tool pattern. Each of the 7 DuckDB build steps maps to a module in `src/`, and the `scripts/` directory provides entry points for running the full pipeline or individual steps. The `config/` directory holds YAML configurations for different build profiles, making it easy to switch between release, debug, and custom builds.

---

## Configuration

Build behavior is controlled through YAML config files and/or CLI flags. CLI flags override YAML values.

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `build.type` | CMake build type | `Release` |
| `build.generator` | Build system (Ninja or Unix Makefiles) | `Ninja` |
| `build.unity_build` | Combine source files for faster builds | `true` |
| `build.parallel_jobs` | Parallel compilation jobs (0 = auto) | `0` |
| `extensions.extra` | Additional extensions to include | `[]` |
| `extensions.skip` | Extensions to exclude | `[]` |
| `extensions.jemalloc` | Use jemalloc on Linux x86_64 | `true` |
| `environment.use_ccache` | Use ccache if available | `true` |
| `environment.use_ninja` | Use Ninja if available | `true` |
| `test.run_after_build` | Run tests after building | `true` |
| `test.test_suite` | Test suite: `fast` (~1 min) or `all` (~1 hr) | `fast` |

### Custom Configuration

Create `config/local.yaml` for personal overrides (gitignored):

```yaml
build:
  type: "Debug"
  parallel_jobs: 8

extensions:
  extra:
    - "json"
    - "httpfs"

test:
  test_suite: "fast"
```

---

## Detailed Usage

### Build Pipeline Steps

The pipeline executes 7 logical steps (consolidated into 5 execution phases):

| Step | Name | What it does |
|------|------|-------------|
| 1 | Environment Setup | Validates CMake, compiler, Python, Git, Ninja, ccache |
| 2 | Configure Extensions | Determines which extensions to build, writes CMake config |
| 3 | CMake Configuration | Generates build files (Ninja/Makefiles) in the build directory |
| 4 | Compile | Builds third-party deps, core library, and executables |
| 5 | Verify Build | Runs the unit test suite to confirm correctness |

Steps 4-6 from the original DuckDB build process (third-party deps, core library, executables) are handled together by `cmake --build`, which resolves the dependency ordering automatically.

### Standalone Tools

**Check environment without building:**
```bash
python scripts/check_environment.py
python scripts/check_environment.py --install  # auto-install missing packages
```

**Verify an existing build:**
```bash
python scripts/verify_build.py ./duckdb-source/build/release
python scripts/verify_build.py ./duckdb-source/build/debug --suite all
python scripts/verify_build.py ./path/to/build --filter "[parser]"
```

### Advanced Options

**Pass CMake variables directly:**
```bash
python scripts/build.py -D BUILD_BENCHMARKS=TRUE -D ENABLE_SANITIZER=TRUE
```

**Build with an existing source checkout:**
```bash
python scripts/build.py --source-dir /path/to/duckdb
```

**Use Makefiles instead of Ninja:**
```bash
python scripts/build.py --no-ninja
```

**Control parallelism:**
```bash
python scripts/build.py -j 4  # Limit to 4 parallel jobs
```

---

## Development

### Running Tests

```bash
# Run all tests
pytest tests/

# Run with verbose output
pytest tests/ -v
```

### Code Style

The project uses standard Python conventions with type hints throughout.

---

## References

- [DuckDB GitHub Repository](https://github.com/duckdb/duckdb)
- [DuckDB Build Guide](https://duckdb.org/docs/stable/dev/building/overview)
- [DuckDB Contributing Guide](https://github.com/duckdb/duckdb/blob/main/CONTRIBUTING.md)
- [DuckDB Extension System](https://github.com/duckdb/duckdb/blob/main/extension/README.md)

---

## License

MIT
