"""
NetBSD Builder - Logging Module
Provides structured, colorized console and file logging for the build process.
"""

import logging
import sys
from datetime import datetime
from pathlib import Path


# ANSI color codes
class Colors:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    RED     = "\033[91m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    BLUE    = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN    = "\033[96m"
    WHITE   = "\033[97m"
    GREY    = "\033[90m"


class ColorFormatter(logging.Formatter):
    """Colorize log output based on level."""

    LEVEL_COLORS = {
        logging.DEBUG:    Colors.GREY,
        logging.INFO:     Colors.CYAN,
        logging.WARNING:  Colors.YELLOW,
        logging.ERROR:    Colors.RED,
        logging.CRITICAL: Colors.RED + Colors.BOLD,
    }

    def format(self, record: logging.LogRecord) -> str:
        color = self.LEVEL_COLORS.get(record.levelno, Colors.RESET)
        record.levelname = f"{color}{record.levelname:<8}{Colors.RESET}"
        record.msg = f"{color}{record.msg}{Colors.RESET}"
        return super().format(record)


def setup_logger(
    name: str = "netbsd_builder",
    log_file: str | None = None,
    verbose: bool = False,
) -> logging.Logger:
    """
    Configure and return the root builder logger.

    Args:
        name:     Logger name (used as prefix in output).
        log_file: Optional path to a log file.  If None, file logging is skipped.
        verbose:  When True, set level to DEBUG; otherwise INFO.

    Returns:
        Configured :class:`logging.Logger` instance.
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.handlers.clear()

    # ── Console handler ──────────────────────────────────────────────────────
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    console_fmt = ColorFormatter(
        fmt="%(asctime)s  %(levelname)s  %(message)s",
        datefmt="%H:%M:%S",
    )
    console_handler.setFormatter(console_fmt)
    logger.addHandler(console_handler)

    # ── File handler ─────────────────────────────────────────────────────────
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_fmt = logging.Formatter(
            fmt="%(asctime)s  %(levelname)-8s  %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler.setFormatter(file_fmt)
        logger.addHandler(file_handler)

    return logger


def section(logger: logging.Logger, title: str) -> None:
    """Print a visible section banner to make build phases easy to locate."""
    bar = "─" * 60
    logger.info("%s%s%s", Colors.BOLD + Colors.BLUE, bar, Colors.RESET)
    logger.info(
        "%s▶  %s%s",
        Colors.BOLD + Colors.BLUE,
        title.upper(),
        Colors.RESET,
    )
    logger.info("%s%s%s", Colors.BOLD + Colors.BLUE, bar, Colors.RESET)


def success(logger: logging.Logger, message: str) -> None:
    """Log a success message (green, bold)."""
    logger.info("%s✔  %s%s", Colors.BOLD + Colors.GREEN, message, Colors.RESET)


def failure(logger: logging.Logger, message: str) -> None:
    """Log a failure message (red, bold)."""
    logger.error("%s✘  %s%s", Colors.BOLD + Colors.RED, message, Colors.RESET)
