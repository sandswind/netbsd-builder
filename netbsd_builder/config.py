"""
NetBSD Builder - Configuration Module
Manages build configuration via dataclasses and TOML / environment variables.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Optional

# tomllib is stdlib in Python 3.11+; fall back to tomli on older versions.
if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomli as tomllib  # type: ignore[no-reuse-import]
    except ImportError:
        tomllib = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Supported architectures (MACHINE → default MACHINE_ARCH)
# Source: build.sh -m option documentation
# ---------------------------------------------------------------------------
MACHINE_ARCH_MAP: dict[str, str] = {
    # x86 / x86-64
    "i386":       "i386",
    "amd64":      "x86_64",
    # ARM
    "evbarm":     "arm",
    "evbarm-eb":  "armeb",
    "evbarm-el":  "armel",
    # MIPS
    "evbmips":    "",          # requires explicit -a
    "evbmips-eb": "mipseb",
    "evbmips-el": "mipsel",
    # SH3
    "evbsh3":     "",          # requires explicit -a
    "evbsh3-eb":  "sh3eb",
    "evbsh3-el":  "sh3el",
    # SPARC
    "sparc":      "sparc",
    "sparc64":    "sparc64",
    # PowerPC
    "macppc":     "powerpc",
    "evbppc":     "powerpc",
    # MIPS (SB)
    "sbmips":     "",
    "sbmips-eb":  "mipseb",
    "sbmips-el":  "mipsel",
    # Alpha
    "alpha":      "alpha",
    # VAX
    "vax":        "vax",
    # HPPA
    "hppa":       "hppa",
    # m68k
    "amiga":      "m68k",
    "mac68k":     "m68k",
}

SUPPORTED_OPERATIONS = [
    "tools",
    "obj",
    "build",
    "distribution",
    "release",
    "kernel",
    "releasekernel",
    "sets",
    "sourcesets",
    "install",
]


@dataclass
class BuildConfig:
    """
    Represents a complete NetBSD build configuration.

    Attributes mirror the flags accepted by the official ``build.sh`` script as
    documented in the NetBSD BUILDING(8) man-page.
    """

    # ── Source & output paths ────────────────────────────────────────────────
    src_dir: Path = Path("/usr/src")
    """Root of the NetBSD source tree."""

    dest_dir: Optional[Path] = None
    """DESTDIR – where the built system is installed (build.sh -D)."""

    tools_dir: Optional[Path] = None
    """TOOLDIR – where host build tools are placed (build.sh -T)."""

    obj_dir: Optional[Path] = None
    """MAKEOBJDIRPREFIX – top-level object directory (build.sh -M / -O)."""

    release_dir: Optional[Path] = None
    """RELEASEDIR – where release sets are written (build.sh -R)."""

    x11_src_dir: Optional[Path] = None
    """X11SRCDIR – X11R6 source directory (build.sh -X)."""

    # ── Target platform ──────────────────────────────────────────────────────
    machine: str = "amd64"
    """MACHINE – target machine type (build.sh -m)."""

    machine_arch: str = ""
    """MACHINE_ARCH – target architecture (build.sh -a). Auto-derived if empty."""

    # ── Build operation ──────────────────────────────────────────────────────
    operation: str = "build"
    """Primary build.sh operation (tools / obj / build / distribution / release …)."""

    kernel_config: Optional[str] = None
    """Kernel configuration name for kernel= and releasekernel= operations."""

    install_dir: Optional[Path] = None
    """Destination for the install= operation."""

    # ── Parallelism & verbosity ──────────────────────────────────────────────
    jobs: int = 1
    """Number of parallel make jobs (build.sh -j)."""

    make_verbose: int = 2
    """MAKEVERBOSE level 0-2 (build.sh -N)."""

    verbose: bool = False
    """Extra Python-level verbosity (enables DEBUG logging)."""

    # ── Feature flags (MK* variables) ────────────────────────────────────────
    mk_crypto: bool = True
    """MKCRYPTO – include cryptographic code."""

    mk_x11: bool = False
    """MKX11 – build X11R6 from X11SRCDIR."""

    mk_update: bool = False
    """MKUPDATE – skip reinstalling up-to-date files."""

    mk_unprived: bool = False
    """MKUNPRIVED – unprivileged install mode (build.sh -U)."""

    mk_obj_dirs: bool = True
    """MKOBJDIRS – create object directories automatically."""

    # ── Misc flags ───────────────────────────────────────────────────────────
    clean: bool = False
    """Remove DESTDIR and TOOLDIR before building (build.sh -r)."""

    expert_mode: bool = False
    """Expert mode – bypass sanity checks (build.sh -E). Use with caution."""

    dry_run: bool = False
    """Show commands that would be run without executing them (build.sh -n)."""

    build_id: Optional[str] = None
    """BUILDID – appended to object directory names and wrapper name (build.sh -B)."""

    # ── Log file ─────────────────────────────────────────────────────────────
    log_file: Optional[Path] = None
    """Path for the build log file.  Auto-generated if None."""

    # ── Extra make variables ─────────────────────────────────────────────────
    extra_vars: dict[str, str] = field(default_factory=dict)
    """Arbitrary VAR=value pairs forwarded to make / build.sh via -V."""

    # ── Unset variables ──────────────────────────────────────────────────────
    unset_vars: list[str] = field(default_factory=list)
    """Variable names to unset in the nbmake wrapper (build.sh -Z)."""

    # =========================================================================
    # Post-init processing
    # =========================================================================

    def __post_init__(self) -> None:
        # Convert strings to Path objects where needed
        for f in fields(self):
            val = getattr(self, f.name)
            if f.type in ("Optional[Path]", "Path") and isinstance(val, str):
                setattr(self, f.name, Path(val) if val else None)

        # Auto-derive MACHINE_ARCH from MACHINE if not explicitly given
        if not self.machine_arch:
            self.machine_arch = MACHINE_ARCH_MAP.get(self.machine, "")

        # Default log file next to obj_dir or in /tmp
        if self.log_file is None:
            base = self.obj_dir or Path("/tmp")
            ts = __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S")
            self.log_file = base / f"netbsd_build_{ts}.log"

    # =========================================================================
    # Validation
    # =========================================================================

    def validate(self) -> list[str]:
        """
        Validate the configuration and return a list of error strings.
        An empty list means the configuration is valid.
        """
        errors: list[str] = []

        if not self.src_dir.exists():
            errors.append(f"src_dir does not exist: {self.src_dir}")

        build_sh = self.src_dir / "build.sh"
        if not build_sh.exists():
            errors.append(f"build.sh not found in src_dir: {build_sh}")

        if self.machine not in MACHINE_ARCH_MAP:
            errors.append(
                f"Unknown machine '{self.machine}'. "
                f"Supported: {', '.join(sorted(MACHINE_ARCH_MAP))}"
            )

        if self.operation not in SUPPORTED_OPERATIONS:
            errors.append(
                f"Unknown operation '{self.operation}'. "
                f"Supported: {', '.join(SUPPORTED_OPERATIONS)}"
            )

        if self.operation in ("kernel", "releasekernel") and not self.kernel_config:
            errors.append(
                f"operation '{self.operation}' requires --kernel-config / kernel_config"
            )

        if self.operation == "install" and not self.install_dir:
            errors.append("operation 'install' requires --install-dir / install_dir")

        if self.jobs < 1:
            errors.append(f"jobs must be >= 1, got {self.jobs}")

        if self.make_verbose not in (0, 1, 2):
            errors.append(f"make_verbose must be 0, 1, or 2; got {self.make_verbose}")

        return errors

    # =========================================================================
    # build.sh argument builder
    # =========================================================================

    def to_build_sh_args(self) -> list[str]:
        """
        Convert this configuration into a list of arguments for ``build.sh``.
        """
        args: list[str] = []

        args += ["-m", self.machine]

        if self.machine_arch:
            args += ["-a", self.machine_arch]

        if self.dest_dir:
            args += ["-D", str(self.dest_dir)]

        if self.tools_dir:
            args += ["-T", str(self.tools_dir)]

        if self.obj_dir:
            args += ["-M", str(self.obj_dir)]

        if self.release_dir:
            args += ["-R", str(self.release_dir)]

        if self.x11_src_dir:
            args += ["-X", str(self.x11_src_dir)]

        if self.build_id:
            args += ["-B", self.build_id]

        if self.jobs > 1:
            args += ["-j", str(self.jobs)]

        args += ["-N", str(self.make_verbose)]

        if self.mk_unprived:
            args.append("-U")

        if self.mk_update:
            args.append("-u")

        if self.mk_x11:
            args.append("-x")

        if self.clean:
            args.append("-r")

        if self.expert_mode:
            args.append("-E")

        if self.dry_run:
            args.append("-n")

        if not self.mk_obj_dirs:
            args.append("-o")

        # Extra make variables
        for var, val in self.extra_vars.items():
            args += ["-V", f"{var}={val}" if val else f"-V{var}"]

        # MK* flags as -V variables
        mk_flags = {
            "MKCRYPTO": self.mk_crypto,
        }
        for var, enabled in mk_flags.items():
            args += ["-V", f"{var}={'yes' if enabled else 'no'}"]

        # Unset variables
        for var in self.unset_vars:
            args += ["-Z", var]

        # ── Operation ────────────────────────────────────────────────────────
        if self.operation == "kernel":
            args.append(f"kernel={self.kernel_config}")
        elif self.operation == "releasekernel":
            args.append(f"releasekernel={self.kernel_config}")
        elif self.operation == "install":
            args.append(f"install={self.install_dir}")
        else:
            args.append(self.operation)

        return args

    # =========================================================================
    # Serialization helpers
    # =========================================================================

    def to_dict(self) -> dict:
        """Return a plain dict representation (suitable for TOML serialisation)."""
        result = {}
        for f in fields(self):
            val = getattr(self, f.name)
            if isinstance(val, Path):
                val = str(val)
            elif isinstance(val, dict):
                val = dict(val)
            elif isinstance(val, list):
                val = list(val)
            result[f.name] = val
        return result

    # =========================================================================
    # Class-level factories
    # =========================================================================

    @classmethod
    def from_toml(cls, path: str | Path) -> "BuildConfig":
        """Load configuration from a TOML file."""
        if tomllib is None:
            raise ImportError(
                "TOML support requires Python 3.11+ or 'pip install tomli'"
            )
        path = Path(path)
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
        return cls(**data)

    @classmethod
    def from_env(cls) -> "BuildConfig":
        """
        Populate a BuildConfig from environment variables.

        Recognised env vars (all optional):
            NETBSD_SRC_DIR, NETBSD_DEST_DIR, NETBSD_TOOLS_DIR,
            NETBSD_OBJ_DIR, NETBSD_RELEASE_DIR, NETBSD_MACHINE,
            NETBSD_MACHINE_ARCH, NETBSD_OPERATION, NETBSD_KERNEL_CONFIG,
            NETBSD_JOBS, NETBSD_MK_UNPRIVED, NETBSD_DRY_RUN
        """
        kwargs: dict = {}

        def _env(key: str, default=None):
            return os.environ.get(key, default)

        if v := _env("NETBSD_SRC_DIR"):
            kwargs["src_dir"] = Path(v)
        if v := _env("NETBSD_DEST_DIR"):
            kwargs["dest_dir"] = Path(v)
        if v := _env("NETBSD_TOOLS_DIR"):
            kwargs["tools_dir"] = Path(v)
        if v := _env("NETBSD_OBJ_DIR"):
            kwargs["obj_dir"] = Path(v)
        if v := _env("NETBSD_RELEASE_DIR"):
            kwargs["release_dir"] = Path(v)
        if v := _env("NETBSD_MACHINE"):
            kwargs["machine"] = v
        if v := _env("NETBSD_MACHINE_ARCH"):
            kwargs["machine_arch"] = v
        if v := _env("NETBSD_OPERATION"):
            kwargs["operation"] = v
        if v := _env("NETBSD_KERNEL_CONFIG"):
            kwargs["kernel_config"] = v
        if v := _env("NETBSD_JOBS"):
            kwargs["jobs"] = int(v)
        if v := _env("NETBSD_MK_UNPRIVED"):
            kwargs["mk_unprived"] = v.lower() in ("1", "yes", "true")
        if v := _env("NETBSD_DRY_RUN"):
            kwargs["dry_run"] = v.lower() in ("1", "yes", "true")

        return cls(**kwargs)
