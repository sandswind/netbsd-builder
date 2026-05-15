# NetBSD Builder

A Python / Shell front-end for building [NetBSD](https://www.netbsd.org) from source via the official `build.sh` script.

> Reference: [Chapter 33 — Cross-compiling NetBSD with build.sh](https://www.netbsd.org/docs/guide/en/chap-build.html)

---

## Features

| Feature | Details |
|---|---|
| **Full `build.sh` coverage** | All flags (`-m`, `-a`, `-D`, `-T`, `-M`, `-R`, `-j`, `-U`, `-u`, `-x`, `-r`, `-E`, `-n`, …) |
| **All operations** | `tools` · `obj` · `build` · `distribution` · `release` · `kernel=CONF` · `releasekernel=CONF` · `sets` · `sourcesets` · `install=DIR` |
| **TOML config file** | Load full build config from `example_config.toml` |
| **Environment variables** | All settings can be driven by `NETBSD_*` env vars |
| **Colorized logging** | Section banners, per-level colors, optional file log |
| **Dry-run mode** | Preview the exact `build.sh` command without executing |
| **Python API** | Import `NetBSDBuilder` directly in your own scripts |
| **Shell wrapper** | `build_netbsd.sh` — zero Python boilerplate for shell users |

---

## Requirements

- Python 3.8+
- A NetBSD source tree with `build.sh` (e.g. from CVS, a tar snapshot, or `git clone`)
- C and C++ compilers on the host (to bootstrap the toolchain)

---

## Installation

```sh
# From source
pip install .

# Editable / development install
pip install -e .
```

After installation the `netbsd-build` command is available in your PATH.

---

## Quick Start

### Shell wrapper (no Python knowledge needed)

```sh
chmod +x build_netbsd.sh

# Dry-run: show the build.sh command that would be executed
./build_netbsd.sh -s /usr/src -m amd64 -n build

# Build tools + GENERIC kernel
./build_netbsd.sh -s /usr/src -m amd64 tools
./build_netbsd.sh -s /usr/src -m amd64 kernel=GENERIC

# Unprivileged full distribution on 8 cores
./build_netbsd.sh -s /usr/src -m amd64 -U -j 8 distribution

# Full release with custom directories
./build_netbsd.sh -s /usr/src -m evbarm-el \
    -D /build/dest -T /build/tools -M /build/obj \
    -R /build/release -j 4 release

# Install distribution as root
./build_netbsd.sh -s /usr/src -m amd64 -U install=/
```

### CLI (`netbsd-build`)

```sh
# Same operations via the installed CLI
netbsd-build -s /usr/src -m amd64 -n build
netbsd-build -s /usr/src -m amd64 -U -j 8 distribution
netbsd-build -s /usr/src -m amd64 -k GENERIC kernel
netbsd-build -s /usr/src -m evbarm-el -U -j 4 -R /build/release release

# Load from TOML config (then optionally override individual flags)
netbsd-build -c example_config.toml build
```

### Python API

```python
from pathlib import Path
from netbsd_builder import BuildConfig, NetBSDBuilder

cfg = BuildConfig(
    src_dir     = Path("/usr/src"),
    machine     = "amd64",
    obj_dir     = Path("/build/obj"),
    dest_dir    = Path("/build/dest"),
    tools_dir   = Path("/build/tools"),
    release_dir = Path("/build/release"),
    jobs        = 8,
    mk_unprived = True,
    operation   = "release",
)

builder = NetBSDBuilder(cfg)
exit_code = builder.run()
```

Individual phases:

```python
builder.build_tools()
builder.build_obj()
builder.build_kernel("GENERIC")
builder.build_distribution()
builder.build_release()
builder.install_world(Path("/"))
```

---

## Configuration File (TOML)

Copy and edit `example_config.toml`:

```toml
src_dir      = "/usr/src"
machine      = "amd64"
machine_arch = "x86_64"
dest_dir     = "/build/dest"
tools_dir    = "/build/tools"
obj_dir      = "/build/obj"
release_dir  = "/build/release"
operation    = "release"
jobs         = 8
mk_unprived  = true
mk_update    = false
dry_run      = false

[extra_vars]
MKLINT = "no"
```

---

## Environment Variables

All settings can be provided via environment variables (CLI flags take precedence):

| Variable | Equivalent flag | Description |
|---|---|---|
| `NETBSD_SRC_DIR` | `-s` | Source tree root |
| `NETBSD_DEST_DIR` | `-D` | DESTDIR |
| `NETBSD_TOOLS_DIR` | `-T` | TOOLDIR |
| `NETBSD_OBJ_DIR` | `-M` | MAKEOBJDIRPREFIX |
| `NETBSD_RELEASE_DIR` | `-R` | RELEASEDIR |
| `NETBSD_MACHINE` | `-m` | Target machine |
| `NETBSD_MACHINE_ARCH` | `-a` | Target arch |
| `NETBSD_OPERATION` | positional | Build operation |
| `NETBSD_KERNEL_CONFIG` | `-k` | Kernel config |
| `NETBSD_JOBS` | `-j` | Parallel jobs |
| `NETBSD_MK_UNPRIVED` | `-U` | Unprivileged mode |
| `NETBSD_DRY_RUN` | `-n` | Dry run |

---

## Supported Machines

| `--machine` / `-m` | `MACHINE_ARCH` |
|---|---|
| `amd64` | `x86_64` |
| `i386` | `i386` |
| `evbarm` / `evbarm-el` / `evbarm-eb` | `arm` / `armel` / `armeb` |
| `evbmips-eb` / `evbmips-el` | `mipseb` / `mipsel` |
| `evbsh3-eb` / `evbsh3-el` | `sh3eb` / `sh3el` |
| `sparc` / `sparc64` | `sparc` / `sparc64` |
| `macppc` / `evbppc` | `powerpc` |
| `alpha` | `alpha` |
| `vax` | `vax` |
| `amiga` / `mac68k` | `m68k` |

---

## Project Structure

```
netbsd-builder/
├── build_netbsd.sh          # Shell wrapper (no Python needed)
├── example_config.toml      # Sample TOML configuration
├── pyproject.toml           # Python package metadata
└── netbsd_builder/
    ├── __init__.py          # Public API
    ├── cli.py               # netbsd-build CLI entry point
    ├── builder.py           # Core build orchestrator (NetBSDBuilder)
    ├── config.py            # BuildConfig dataclass + TOML/env loading
    └── logger.py            # Colorized logging helpers
```

---

## License

BSD 2-Clause. See [NetBSD license](https://www.netbsd.org/about/redistribution.html).
