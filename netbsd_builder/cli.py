"""
NetBSD Builder - CLI Entry Point
Provides the ``netbsd-build`` command exposed via pyproject.toml / setup.cfg.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .builder import NetBSDBuilder
from .config import BuildConfig, MACHINE_ARCH_MAP, SUPPORTED_OPERATIONS


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="netbsd-build",
        description=(
            "NetBSD OS Builder — Python front-end for build.sh.\n\n"
            "Reference: https://www.netbsd.org/docs/guide/en/chap-build.html"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=_EXAMPLES,
    )

    # ── Source / output paths ────────────────────────────────────────────────
    paths = parser.add_argument_group("Paths")
    paths.add_argument(
        "-s", "--src-dir",
        default="/usr/src",
        metavar="DIR",
        help="NetBSD source tree root (default: /usr/src)",
    )
    paths.add_argument(
        "-D", "--dest-dir",
        metavar="DIR",
        help="DESTDIR — where the built system is installed (build.sh -D)",
    )
    paths.add_argument(
        "-T", "--tools-dir",
        metavar="DIR",
        help="TOOLDIR — host build tools directory (build.sh -T)",
    )
    paths.add_argument(
        "-M", "--obj-dir",
        metavar="DIR",
        help="MAKEOBJDIRPREFIX — object directory prefix (build.sh -M)",
    )
    paths.add_argument(
        "-R", "--release-dir",
        metavar="DIR",
        help="RELEASEDIR — release output directory (build.sh -R)",
    )
    paths.add_argument(
        "-X", "--x11-src-dir",
        metavar="DIR",
        help="X11SRCDIR — X11R6 source directory (build.sh -X)",
    )

    # ── Target platform ──────────────────────────────────────────────────────
    target = parser.add_argument_group("Target Platform")
    target.add_argument(
        "-m", "--machine",
        default="amd64",
        metavar="MACHINE",
        help=(
            "Target machine type (build.sh -m). "
            f"Supported: {', '.join(sorted(MACHINE_ARCH_MAP))}. "
            "Default: amd64"
        ),
    )
    target.add_argument(
        "-a", "--machine-arch",
        default="",
        metavar="ARCH",
        help=(
            "Target MACHINE_ARCH (build.sh -a). "
            "Auto-derived from --machine if not set."
        ),
    )

    # ── Operation ────────────────────────────────────────────────────────────
    ops = parser.add_argument_group("Build Operation")
    ops.add_argument(
        "operation",
        choices=SUPPORTED_OPERATIONS,
        metavar="OPERATION",
        help=(
            "Build operation to perform. "
            f"One of: {', '.join(SUPPORTED_OPERATIONS)}."
        ),
    )
    ops.add_argument(
        "-k", "--kernel-config",
        metavar="CONF",
        help="Kernel configuration name (required for kernel / releasekernel operations).",
    )
    ops.add_argument(
        "--install-dir",
        metavar="DIR",
        help="Target directory for the 'install' operation.",
    )

    # ── Build flags ──────────────────────────────────────────────────────────
    flags = parser.add_argument_group("Build Flags")
    flags.add_argument(
        "-j", "--jobs",
        type=int,
        default=1,
        metavar="N",
        help="Number of parallel make jobs (build.sh -j). Default: 1",
    )
    flags.add_argument(
        "-U", "--unprived",
        action="store_true",
        help="MKUNPRIVED=yes — unprivileged install (build.sh -U)",
    )
    flags.add_argument(
        "-u", "--update",
        action="store_true",
        help="MKUPDATE=yes — skip reinstalling up-to-date files (build.sh -u)",
    )
    flags.add_argument(
        "-x", "--x11",
        action="store_true",
        help="MKX11=yes — build X11R6 (build.sh -x)",
    )
    flags.add_argument(
        "-r", "--clean",
        action="store_true",
        help="Remove DESTDIR and TOOLDIR before building (build.sh -r)",
    )
    flags.add_argument(
        "-E", "--expert",
        action="store_true",
        help="Expert mode — bypass sanity checks (build.sh -E)",
    )
    flags.add_argument(
        "-B", "--build-id",
        metavar="ID",
        help="BUILDID — appended to object dir names and wrapper name (build.sh -B)",
    )
    flags.add_argument(
        "-N", "--make-verbose",
        type=int,
        choices=[0, 1, 2],
        default=2,
        metavar="LEVEL",
        help="MAKEVERBOSE level 0-2 (build.sh -N). Default: 2",
    )
    flags.add_argument(
        "--no-mk-crypto",
        action="store_true",
        help="Disable crypto code (MKCRYPTO=no)",
    )

    # ── Misc ─────────────────────────────────────────────────────────────────
    misc = parser.add_argument_group("Miscellaneous")
    misc.add_argument(
        "-n", "--dry-run",
        action="store_true",
        help="Show build.sh command without executing (build.sh -n)",
    )
    misc.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable DEBUG-level logging",
    )
    misc.add_argument(
        "-l", "--log-file",
        metavar="FILE",
        help="Write build log to FILE (auto-named if omitted)",
    )
    misc.add_argument(
        "-c", "--config",
        metavar="FILE",
        help="Load build configuration from a TOML file",
    )
    misc.add_argument(
        "--var",
        action="append",
        metavar="VAR=VALUE",
        dest="extra_vars",
        default=[],
        help="Extra make variable (may be repeated, e.g. --var MKLINT=no)",
    )

    return parser


_EXAMPLES = """
Examples:
  # Build toolchain then a GENERIC kernel (dry run preview)
  netbsd-build -s /usr/src -m amd64 -n tools
  netbsd-build -s /usr/src -m amd64 -k GENERIC -n kernel

  # Unprivileged full distribution on 8 cores
  netbsd-build -s /usr/src -m amd64 -U -j 8 distribution

  # Full release with custom directories
  netbsd-build -s /usr/src -m evbarm-el \\
      -D /build/dest -T /build/tools -M /build/obj \\
      -R /build/release -j 4 release

  # Cross-build release for Raspberry Pi (ARM little-endian)
  netbsd-build -s /usr/src -m evbarm-el -U -j 8 -R /build/rpi release

  # Install a previously built distribution (run as root)
  netbsd-build -s /usr/src -m amd64 -U --install-dir / install

  # Load config from TOML file
  netbsd-build -c my_build.toml build
"""


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    # ── TOML config takes lowest priority; CLI overrides everything ──────────
    if args.config:
        cfg = BuildConfig.from_toml(args.config)
        # Override TOML values with explicitly provided CLI args
        cfg.operation = args.operation
        if args.src_dir != "/usr/src":
            cfg.src_dir = Path(args.src_dir)
    else:
        extra_vars: dict[str, str] = {}
        for item in args.extra_vars:
            if "=" in item:
                k, _, v = item.partition("=")
                extra_vars[k.strip()] = v.strip()
            else:
                extra_vars[item.strip()] = ""

        cfg = BuildConfig(
            src_dir=Path(args.src_dir),
            dest_dir=Path(args.dest_dir) if args.dest_dir else None,
            tools_dir=Path(args.tools_dir) if args.tools_dir else None,
            obj_dir=Path(args.obj_dir) if args.obj_dir else None,
            release_dir=Path(args.release_dir) if args.release_dir else None,
            x11_src_dir=Path(args.x11_src_dir) if args.x11_src_dir else None,
            machine=args.machine,
            machine_arch=args.machine_arch,
            operation=args.operation,
            kernel_config=args.kernel_config,
            install_dir=Path(args.install_dir) if args.install_dir else None,
            jobs=args.jobs,
            make_verbose=args.make_verbose,
            mk_unprived=args.unprived,
            mk_update=args.update,
            mk_x11=args.x11,
            mk_crypto=not args.no_mk_crypto,
            clean=args.clean,
            expert_mode=args.expert,
            dry_run=args.dry_run,
            verbose=args.verbose,
            log_file=Path(args.log_file) if args.log_file else None,
            build_id=args.build_id,
            extra_vars=extra_vars,
        )

    builder = NetBSDBuilder(cfg)
    return builder.run()


if __name__ == "__main__":
    sys.exit(main())
