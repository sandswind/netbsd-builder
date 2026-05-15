"""
NetBSD Builder - Core Builder Module
Orchestrates the build process by invoking build.sh with correct arguments.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

from .config import BuildConfig
from .logger import setup_logger, section, success, failure


class BuildError(RuntimeError):
    """Raised when a build step fails."""


class NetBSDBuilder:
    """
    High-level interface for building NetBSD from source.

    Wraps the official ``build.sh`` script and exposes each build phase
    as a Python method.  All phases can be run individually or chained
    via :meth:`run`.

    Example::

        from netbsd_builder import BuildConfig, NetBSDBuilder

        cfg = BuildConfig(
            src_dir="/usr/src",
            machine="amd64",
            obj_dir="/usr/obj",
            dest_dir="/usr/dest",
            jobs=8,
            operation="release",
        )
        builder = NetBSDBuilder(cfg)
        builder.run()
    """

    def __init__(self, config: BuildConfig) -> None:
        self.config = config
        self.logger = setup_logger(
            name="netbsd_builder",
            log_file=str(config.log_file) if config.log_file else None,
            verbose=config.verbose,
        )
        self._start_time: float = 0.0

    # =========================================================================
    # Public API
    # =========================================================================

    def run(self) -> int:
        """
        Validate the configuration and execute the configured build operation.

        Returns:
            0 on success, non-zero on failure.
        """
        self._start_time = time.monotonic()

        section(self.logger, "NetBSD Builder Starting")
        self._print_config_summary()

        # ── Validate ─────────────────────────────────────────────────────────
        errors = self.config.validate()
        if errors:
            self.logger.error("Configuration validation failed:")
            for err in errors:
                self.logger.error("  • %s", err)
            return 1

        # ── Optional clean ────────────────────────────────────────────────────
        if self.config.clean:
            self._clean_dirs()

        # ── Dispatch ─────────────────────────────────────────────────────────
        try:
            rc = self._invoke_build_sh()
        except BuildError as exc:
            failure(self.logger, str(exc))
            return 1
        except KeyboardInterrupt:
            self.logger.warning("Build interrupted by user.")
            return 130

        elapsed = time.monotonic() - self._start_time
        if rc == 0:
            success(self.logger, f"Build finished in {self._fmt_duration(elapsed)}")
            self.logger.info("Log written to: %s", self.config.log_file)
        else:
            failure(self.logger, f"Build failed (exit code {rc}) after {self._fmt_duration(elapsed)}")
            self.logger.info("Check the log for details: %s", self.config.log_file)

        return rc

    # ── Individual phase helpers (can be called directly) ───────────────────

    def build_tools(self) -> int:
        """Build only the host toolchain (build.sh tools)."""
        return self._run_phase("tools")

    def build_obj(self) -> int:
        """Create object directories (build.sh obj)."""
        return self._run_phase("obj")

    def build_kernel(self, kernel_config: Optional[str] = None) -> int:
        """
        Build a kernel.

        Args:
            kernel_config: Name of a kernel configuration file (e.g. ``GENERIC``).
                           Falls back to :attr:`BuildConfig.kernel_config`.
        """
        kconf = kernel_config or self.config.kernel_config
        if not kconf:
            raise BuildError("kernel_config must be specified for kernel builds")
        return self._run_phase(f"kernel={kconf}")

    def build_distribution(self) -> int:
        """Build a full distribution (build.sh distribution)."""
        return self._run_phase("distribution")

    def build_release(self) -> int:
        """Build a full release (build.sh release)."""
        return self._run_phase("release")

    def install_world(self, install_dir: Optional[Path] = None) -> int:
        """
        Install the distribution to *install_dir*.

        Args:
            install_dir: Target directory.  Falls back to
                         :attr:`BuildConfig.install_dir`.
        """
        idir = install_dir or self.config.install_dir
        if not idir:
            raise BuildError("install_dir must be specified for install operation")
        return self._run_phase(f"install={idir}")

    # =========================================================================
    # Internal helpers
    # =========================================================================

    def _run_phase(self, phase: str) -> int:
        """
        Execute a single build.sh phase, overriding the configured operation.
        """
        original_op = self.config.operation
        original_kc = self.config.kernel_config

        # Parse compound operations like "kernel=GENERIC"
        if "=" in phase:
            op, _, val = phase.partition("=")
            self.config.operation = op
            if op in ("kernel", "releasekernel"):
                self.config.kernel_config = val
            elif op == "install":
                self.config.install_dir = Path(val)
        else:
            self.config.operation = phase

        try:
            return self._invoke_build_sh()
        finally:
            self.config.operation = original_op
            self.config.kernel_config = original_kc

    def _build_sh_cmd(self) -> list[str]:
        """Return the full command list to invoke build.sh."""
        build_sh = self.config.src_dir / "build.sh"
        return ["/bin/sh", str(build_sh)] + self.config.to_build_sh_args()

    def _invoke_build_sh(self) -> int:
        """
        Invoke build.sh with the configured arguments.

        Streams stdout/stderr in real-time and also writes to the log file.
        Returns the process exit code.
        """
        cmd = self._build_sh_cmd()

        section(self.logger, f"Running: {self.config.operation}")
        self.logger.debug("Command: %s", " ".join(cmd))

        env = self._build_env()

        if self.config.dry_run:
            self.logger.info("[DRY RUN] Would execute: %s", " ".join(cmd))
            return 0

        try:
            process = subprocess.Popen(
                cmd,
                cwd=str(self.config.src_dir),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except FileNotFoundError as exc:
            raise BuildError(f"Failed to start build.sh: {exc}") from exc

        assert process.stdout is not None
        log_fh = None
        if self.config.log_file:
            Path(self.config.log_file).parent.mkdir(parents=True, exist_ok=True)
            log_fh = open(self.config.log_file, "a", encoding="utf-8")

        try:
            for line in process.stdout:
                line = line.rstrip("\n")
                self.logger.debug("%s", line)
                if log_fh:
                    log_fh.write(line + "\n")
                    log_fh.flush()
        finally:
            if log_fh:
                log_fh.close()

        process.wait()
        return process.returncode

    def _build_env(self) -> dict[str, str]:
        """
        Build the environment dictionary for the build.sh subprocess.
        """
        env = dict(os.environ)

        # Ensure PATH contains /usr/bin and /bin at minimum
        path_parts = env.get("PATH", "").split(":")
        for p in ("/usr/bin", "/bin", "/usr/sbin", "/sbin"):
            if p not in path_parts:
                path_parts.insert(0, p)
        env["PATH"] = ":".join(path_parts)

        # Forward MACHINE / MACHINE_ARCH into environment as well
        env["MACHINE"] = self.config.machine
        if self.config.machine_arch:
            env["MACHINE_ARCH"] = self.config.machine_arch

        # Optional TOOLDIR / DESTDIR overrides (build.sh flags take precedence,
        # but setting them here avoids surprises with recursive makes).
        if self.config.tools_dir:
            env["TOOLDIR"] = str(self.config.tools_dir)
        if self.config.dest_dir:
            env["DESTDIR"] = str(self.config.dest_dir)

        return env

    def _clean_dirs(self) -> None:
        """Remove DESTDIR and TOOLDIR before building."""
        for label, path in [
            ("DESTDIR", self.config.dest_dir),
            ("TOOLDIR", self.config.tools_dir),
        ]:
            if path and path.exists():
                self.logger.info("Removing %s: %s", label, path)
                shutil.rmtree(path)

    def _print_config_summary(self) -> None:
        """Print a human-readable build configuration summary."""
        cfg = self.config
        self.logger.info("  Source dir    : %s", cfg.src_dir)
        self.logger.info("  Machine       : %s", cfg.machine)
        self.logger.info("  Machine arch  : %s", cfg.machine_arch or "(auto)")
        self.logger.info("  Operation     : %s", cfg.operation)
        if cfg.kernel_config:
            self.logger.info("  Kernel config : %s", cfg.kernel_config)
        self.logger.info("  Dest dir      : %s", cfg.dest_dir or "(default)")
        self.logger.info("  Tools dir     : %s", cfg.tools_dir or "(default)")
        self.logger.info("  Obj dir       : %s", cfg.obj_dir or "(default)")
        self.logger.info("  Release dir   : %s", cfg.release_dir or "(default)")
        self.logger.info("  Parallel jobs : %s", cfg.jobs)
        self.logger.info("  MKUNPRIVED    : %s", "yes" if cfg.mk_unprived else "no")
        self.logger.info("  MKUPDATE      : %s", "yes" if cfg.mk_update else "no")
        self.logger.info("  MKX11         : %s", "yes" if cfg.mk_x11 else "no")
        self.logger.info("  Dry run       : %s", "yes" if cfg.dry_run else "no")
        self.logger.info("  Log file      : %s", cfg.log_file)

    @staticmethod
    def _fmt_duration(seconds: float) -> str:
        """Format a duration in seconds as a human-readable string."""
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        if h:
            return f"{h}h {m}m {s}s"
        if m:
            return f"{m}m {s}s"
        return f"{s}s"
