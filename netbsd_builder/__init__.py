"""
netbsd_builder — Python front-end for building NetBSD from source.

Reference: https://www.netbsd.org/docs/guide/en/chap-build.html
           https://web.mit.edu/netbsd/src/BUILDING
"""

from .config import BuildConfig, MACHINE_ARCH_MAP, SUPPORTED_OPERATIONS
from .logger import setup_logger, section, success, failure
from .builder import NetBSDBuilder

__all__ = [
    "BuildConfig",
    "MACHINE_ARCH_MAP",
    "SUPPORTED_OPERATIONS",
    "setup_logger",
    "section",
    "success",
    "failure",
    "NetBSDBuilder",
]

__version__ = "1.0.0"
