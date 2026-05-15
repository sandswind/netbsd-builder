#!/bin/sh
# =============================================================================
# build_netbsd.sh — Shell wrapper for the NetBSD OS Builder (Python)
#
# Usage:
#   ./build_netbsd.sh [OPTIONS] <operation>
#
# Operations:
#   tools           Build host toolchain only
#   obj             Create object directories
#   build           Build the entire NetBSD system   (implies tools + obj)
#   distribution    Build a full distribution        (implies build)
#   release         Build a full release             (implies distribution)
#   kernel=CONF     Build a kernel using config CONF (e.g. kernel=GENERIC)
#   sets            Create distribution sets
#   sourcesets      Create source sets
#   install=DIR     Install distribution to DIR
#
# Options:
#   -s DIR          Source tree directory          (NETBSD_SRC_DIR, default /usr/src)
#   -D DIR          DESTDIR                        (NETBSD_DEST_DIR)
#   -T DIR          TOOLDIR                        (NETBSD_TOOLS_DIR)
#   -M DIR          MAKEOBJDIRPREFIX               (NETBSD_OBJ_DIR)
#   -R DIR          RELEASEDIR                     (NETBSD_RELEASE_DIR)
#   -m MACHINE      Target machine                 (NETBSD_MACHINE, default amd64)
#   -a ARCH         Target MACHINE_ARCH            (NETBSD_MACHINE_ARCH)
#   -j JOBS         Parallel make jobs             (NETBSD_JOBS, default 1)
#   -U              Unprivileged build (MKUNPRIVED=yes)
#   -u              Incremental build  (MKUPDATE=yes)
#   -x              Build X11          (MKX11=yes)
#   -r              Clean DESTDIR/TOOLDIR before build
#   -n              Dry run — show commands, do not execute
#   -v              Verbose / debug output
#   -E              Expert mode (bypass sanity checks)
#   -l FILE         Write build log to FILE
#   -c FILE         Load configuration from TOML file
#   -h              Show this help message
#
# Environment variables (all optional, flags take precedence):
#   NETBSD_SRC_DIR, NETBSD_DEST_DIR, NETBSD_TOOLS_DIR, NETBSD_OBJ_DIR,
#   NETBSD_RELEASE_DIR, NETBSD_MACHINE, NETBSD_MACHINE_ARCH,
#   NETBSD_OPERATION, NETBSD_KERNEL_CONFIG, NETBSD_JOBS,
#   NETBSD_MK_UNPRIVED, NETBSD_DRY_RUN
#
# Examples:
#   # Build tools + GENERIC kernel (dry-run preview)
#   ./build_netbsd.sh -s /usr/src -m amd64 -n tools
#   ./build_netbsd.sh -s /usr/src -m amd64 -n kernel=GENERIC
#
#   # Unprivileged full distribution on 8 cores
#   ./build_netbsd.sh -s /usr/src -m amd64 -U -j 8 distribution
#
#   # Full release with custom dirs
#   ./build_netbsd.sh -s /usr/src -m evbarm-el \
#       -D /build/dest -T /build/tools -M /build/obj \
#       -R /build/release -j 4 release
#
#   # Install previously built distribution as root
#   ./build_netbsd.sh -s /usr/src -m amd64 -U install=/
# =============================================================================

set -e

# ── Defaults ──────────────────────────────────────────────────────────────────
SRC_DIR="${NETBSD_SRC_DIR:-/usr/src}"
DEST_DIR="${NETBSD_DEST_DIR:-}"
TOOLS_DIR="${NETBSD_TOOLS_DIR:-}"
OBJ_DIR="${NETBSD_OBJ_DIR:-}"
RELEASE_DIR="${NETBSD_RELEASE_DIR:-}"
MACHINE="${NETBSD_MACHINE:-amd64}"
MACHINE_ARCH="${NETBSD_MACHINE_ARCH:-}"
JOBS="${NETBSD_JOBS:-1}"
MK_UNPRIVED="${NETBSD_MK_UNPRIVED:-0}"
MK_UPDATE=0
MK_X11=0
CLEAN=0
DRY_RUN="${NETBSD_DRY_RUN:-0}"
VERBOSE=0
EXPERT=0
LOG_FILE=""
TOML_CONFIG=""
OPERATION="${NETBSD_OPERATION:-}"

# ── Colour helpers ─────────────────────────────────────────────────────────────
if [ -t 1 ]; then
    C_RESET="\033[0m"
    C_BOLD="\033[1m"
    C_BLUE="\033[94m"
    C_GREEN="\033[92m"
    C_RED="\033[91m"
    C_YELLOW="\033[93m"
    C_CYAN="\033[96m"
else
    C_RESET="" C_BOLD="" C_BLUE="" C_GREEN="" C_RED="" C_YELLOW="" C_CYAN=""
fi

log_info()    { printf "%b[INFO ]%b  %s\n" "$C_CYAN"    "$C_RESET" "$*"; }
log_ok()      { printf "%b[  OK ]%b  %s\n" "$C_GREEN"   "$C_RESET" "$*"; }
log_warn()    { printf "%b[WARN ]%b  %s\n" "$C_YELLOW"  "$C_RESET" "$*"; }
log_error()   { printf "%b[ERROR]%b  %s\n" "$C_RED"     "$C_RESET" "$*" >&2; }
log_section() { printf "\n%b━━━  %s  ━━━%b\n\n" "$C_BOLD$C_BLUE" "$*" "$C_RESET"; }

die() { log_error "$*"; exit 1; }

# ── Usage ─────────────────────────────────────────────────────────────────────
usage() {
    sed -n '3,/^# ====$/{ s/^# \{0,1\}//; p }' "$0" | head -60
    exit 0
}

# ── Argument parsing ───────────────────────────────────────────────────────────
while getopts ":s:D:T:M:R:m:a:j:UuxrnvEl:c:h" opt; do
    case "$opt" in
        s) SRC_DIR="$OPTARG" ;;
        D) DEST_DIR="$OPTARG" ;;
        T) TOOLS_DIR="$OPTARG" ;;
        M) OBJ_DIR="$OPTARG" ;;
        R) RELEASE_DIR="$OPTARG" ;;
        m) MACHINE="$OPTARG" ;;
        a) MACHINE_ARCH="$OPTARG" ;;
        j) JOBS="$OPTARG" ;;
        U) MK_UNPRIVED=1 ;;
        u) MK_UPDATE=1 ;;
        x) MK_X11=1 ;;
        r) CLEAN=1 ;;
        n) DRY_RUN=1 ;;
        v) VERBOSE=1 ;;
        E) EXPERT=1 ;;
        l) LOG_FILE="$OPTARG" ;;
        c) TOML_CONFIG="$OPTARG" ;;
        h) usage ;;
        :) die "Option -$OPTARG requires an argument." ;;
        \?) die "Unknown option: -$OPTARG" ;;
    esac
done
shift $((OPTIND - 1))

# Remaining positional arg is the operation
if [ -n "$1" ]; then
    OPERATION="$1"
fi

[ -z "$OPERATION" ] && die "No operation specified. Use -h for help."

# ── Locate Python interpreter ─────────────────────────────────────────────────
find_python() {
    for py in python3 python3.11 python3.10 python3.9 python; do
        if command -v "$py" >/dev/null 2>&1; then
            ver=$("$py" -c 'import sys; print(sys.version_info[:2])' 2>/dev/null)
            case "$ver" in
                "(3, "[89]* | "(3, 1"*) echo "$py"; return 0 ;;
            esac
        fi
    done
    return 1
}

PYTHON=$(find_python) || die "Python 3.8+ is required but was not found in PATH."
log_info "Using Python: $PYTHON ($($PYTHON --version 2>&1))"

# ── Locate this script's directory (to find the Python package) ───────────────
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# ── Build Python argument list ────────────────────────────────────────────────
# We'll construct a small inline Python snippet that builds a BuildConfig
# from the shell variables and calls NetBSDBuilder.run().

# Convert shell booleans to Python booleans
py_bool() { [ "$1" -eq 1 ] && echo "True" || echo "False"; }

PY_SRC_DIR="r'${SRC_DIR}'"
PY_DEST_DIR=$([ -n "$DEST_DIR"    ] && printf "r'%s'" "$DEST_DIR"    || echo "None")
PY_TOOLS_DIR=$([ -n "$TOOLS_DIR"  ] && printf "r'%s'" "$TOOLS_DIR"   || echo "None")
PY_OBJ_DIR=$([ -n "$OBJ_DIR"      ] && printf "r'%s'" "$OBJ_DIR"     || echo "None")
PY_REL_DIR=$([ -n "$RELEASE_DIR"  ] && printf "r'%s'" "$RELEASE_DIR" || echo "None")
PY_LOG=$([ -n "$LOG_FILE"         ] && printf "r'%s'" "$LOG_FILE"     || echo "None")
PY_TOML=$([ -n "$TOML_CONFIG"     ] && printf "r'%s'" "$TOML_CONFIG"  || echo "None")

# Parse operation — detect compound forms like kernel=GENERIC or install=/
PY_OP="'${OPERATION}'"
PY_KERNEL_CONFIG="None"
PY_INSTALL_DIR="None"

case "$OPERATION" in
    kernel=*)
        kconf="${OPERATION#kernel=}"
        PY_OP="'kernel'"
        PY_KERNEL_CONFIG="'${kconf}'"
        ;;
    releasekernel=*)
        kconf="${OPERATION#releasekernel=}"
        PY_OP="'releasekernel'"
        PY_KERNEL_CONFIG="'${kconf}'"
        ;;
    install=*)
        idir="${OPERATION#install=}"
        PY_OP="'install'"
        PY_INSTALL_DIR="r'${idir}'"
        ;;
esac

PYTHON_SCRIPT=$(cat <<PYEOF
import sys, os
sys.path.insert(0, r'${SCRIPT_DIR}')

# If a TOML config file was provided, load it first then override with CLI args
toml_path = ${PY_TOML}
if toml_path:
    from netbsd_builder import BuildConfig
    cfg = BuildConfig.from_toml(toml_path)
else:
    from netbsd_builder import BuildConfig
    from pathlib import Path
    cfg = BuildConfig(
        src_dir         = Path(${PY_SRC_DIR}),
        dest_dir        = Path(${PY_DEST_DIR}) if ${PY_DEST_DIR} else None,
        tools_dir       = Path(${PY_TOOLS_DIR}) if ${PY_TOOLS_DIR} else None,
        obj_dir         = Path(${PY_OBJ_DIR}) if ${PY_OBJ_DIR} else None,
        release_dir     = Path(${PY_REL_DIR}) if ${PY_REL_DIR} else None,
        machine         = '${MACHINE}',
        machine_arch    = '${MACHINE_ARCH}',
        operation       = ${PY_OP},
        kernel_config   = ${PY_KERNEL_CONFIG},
        install_dir     = Path(${PY_INSTALL_DIR}) if ${PY_INSTALL_DIR} else None,
        jobs            = ${JOBS},
        mk_unprived     = $(py_bool $MK_UNPRIVED),
        mk_update       = $(py_bool $MK_UPDATE),
        mk_x11          = $(py_bool $MK_X11),
        clean           = $(py_bool $CLEAN),
        dry_run         = $(py_bool $DRY_RUN),
        verbose         = $(py_bool $VERBOSE),
        expert_mode     = $(py_bool $EXPERT),
        log_file        = Path(${PY_LOG}) if ${PY_LOG} else None,
    )

from netbsd_builder import NetBSDBuilder
builder = NetBSDBuilder(cfg)
sys.exit(builder.run())
PYEOF
)

# ── Pre-flight checks ─────────────────────────────────────────────────────────
log_section "NetBSD Builder Pre-flight"

if [ ! -d "$SRC_DIR" ]; then
    die "Source directory not found: $SRC_DIR"
fi

if [ ! -f "$SRC_DIR/build.sh" ]; then
    die "build.sh not found in source directory: $SRC_DIR"
fi

log_info "Source dir : $SRC_DIR"
log_info "Machine    : $MACHINE${MACHINE_ARCH:+ ($MACHINE_ARCH)}"
log_info "Operation  : $OPERATION"
log_info "Jobs       : $JOBS"
[ "$DRY_RUN" -eq 1 ]    && log_warn "DRY RUN — no changes will be made"
[ "$MK_UNPRIVED" -eq 1 ] && log_info "MKUNPRIVED : yes (unprivileged mode)"
[ "$EXPERT" -eq 1 ]      && log_warn "EXPERT MODE — sanity checks bypassed"

# ── Execute ───────────────────────────────────────────────────────────────────
log_section "Starting Build"

"$PYTHON" -c "$PYTHON_SCRIPT"
RC=$?

if [ $RC -eq 0 ]; then
    log_ok "Build completed successfully."
else
    log_error "Build failed with exit code $RC."
fi

exit $RC
