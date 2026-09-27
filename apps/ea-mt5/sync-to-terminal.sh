#!/usr/bin/env bash
#
# Copy the MT5 Expert Advisor and its include tree into the MT5 folder inside a
# Bottles bottle.
#
# Why this exists: the .mq5 is NOT self-contained. It pulls
# ../Include/License/LicenseClient.mqh, which in turn pulls ../Crypto/Hmac.mqh,
# ../Net/Http.mqh and ../Util/Logger.mqh. Copying the .mq5 alone fails to
# compile, and the errors point at the include file rather than at the one you
# opened.
#
# It copies the *contents* of Include/, not the folder itself. Nesting it as
# Include/Include/Crypto/... silently breaks every relative include.
#
# The target is detected exactly, not guessed: MT5 writes an origin.txt into each
# hashed data folder naming the install directory it belongs to, so the folder
# for "MetaTrader 5" is read rather than inferred from timestamps.
#
# The standard library (Trade\Trade.mqh etc.) is NOT copied. It already exists in
# the install folder and MT5 resolves angle-bracket includes from there.
#
# Usage:
#   ./sync-to-terminal.sh                 copy
#   ./sync-to-terminal.sh --dry-run       show what would happen, copy nothing
#   ./sync-to-terminal.sh --install-dir   target "C:\Program Files\MetaTrader 5"
#                                        instead of the hashed data folder
#   ./sync-to-terminal.sh --bottle NAME   use a different bottle
#
# Env overrides: BOTTLES_ROOT, BOTTLE

set -euo pipefail

BOTTLE="${BOTTLE:-Meta-Trade-4}"
BOTTLES_ROOT="${BOTTLES_ROOT:-$HOME/.var/app/com.usebottles.bottles}"
DRY_RUN=0
USE_INSTALL_DIR=0

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run)     DRY_RUN=1 ;;
    --install-dir) USE_INSTALL_DIR=1 ;;
    --bottle)      BOTTLE="${2:?--bottle needs a name}"; shift ;;
    -h|--help)     sed -n '3,25p' "$0" | sed 's/^# \?//'; exit 0 ;;
    *)             echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

SRC="$(cd "$(dirname "$0")" && pwd)/src"
fail() { echo "ERROR: $*" >&2; exit 1; }
run() { if [ "$DRY_RUN" -eq 1 ]; then echo "  [dry-run] $*"; else "$@"; fi; }

# --- locate the bottle -------------------------------------------------------
# User bottles sit at data/bottles/bottles/<name> in some Bottles versions and
# data/bottles/<name> in others, so search instead of assuming a depth.
[ -d "$BOTTLES_ROOT" ] || fail "Bottles not found at $BOTTLES_ROOT"

DRIVE_C="$(find "$BOTTLES_ROOT/data/bottles" -maxdepth 3 -type d \
             -path "*/$BOTTLE/drive_c" 2>/dev/null | head -1)"
[ -n "$DRIVE_C" ] || fail "bottle '$BOTTLE' not found under $BOTTLES_ROOT/data/bottles"

# --- locate the folder to copy into ------------------------------------------
# There are two possible destinations, and choosing the wrong one fails SILENTLY:
# the files copy without error but the terminal never reads them.
#
#   install folder  C:\Program Files\MetaTrader 5\MQL5   -- used with /portable
#   hashed folder   ...\AppData\...\Terminal\<hash>\MQL5   -- used otherwise
#
# The running terminal is consulted first because it is the ground truth.
INSTALL_MQL5="$DRIVE_C/Program Files/MetaTrader 5/MQL5"
TARGET=""

portable_running() { ps -eo args 2>/dev/null | grep -q 'terminal64\.exe.*/portable'; }

count_ea() { find "$1" -maxdepth 1 \( -name '*.mq5' -o -name '*.ex5' \) 2>/dev/null | wc -l; }

hashed_for_mt5() {
  local term d
  for term in "$DRIVE_C"/users/*/AppData/Roaming/MetaQuotes/Terminal; do
    [ -d "$term" ] || continue
    for d in "$term"/*/; do
      [ -f "$d/origin.txt" ] || continue
      # origin.txt is UTF-16, so it reads as null-byte garbage unless stripped.
      if tr -d '\0' < "$d/origin.txt" | grep -q 'MetaTrader 5'; then
        printf '%s' "${d}MQL5"; return 0
      fi
    done
  done
  return 1
}

best_hashed() {
  local best=-1 out="" term d n
  for term in "$DRIVE_C"/users/*/AppData/Roaming/MetaQuotes/Terminal; do
    [ -d "$term" ] || continue
    for d in "$term"/*/; do
      n=$(count_ea "$d/MQL5/Experts")
      if [ "$n" -gt "$best" ]; then best=$n; out="${d}MQL5"; fi
    done
  done
  printf '%s' "$out"
}

if [ "$USE_INSTALL_DIR" -eq 1 ]; then
  TARGET="$INSTALL_MQL5"
  [ -d "$TARGET" ] || fail "install folder has no MQL5/: $TARGET"
else
  if portable_running; then
    # MT5 was started with /portable, so the install folder IS the data folder
    # and the AppData one is ignored entirely.
    TARGET="$INSTALL_MQL5"
    [ -d "$TARGET" ] || fail "install folder has no MQL5/: $TARGET"
  else
    TARGET="$(hashed_for_mt5 || true)"
    [ -n "$TARGET" ] || TARGET="$(best_hashed)"
    if [ -z "$TARGET" ]; then
      fail "no MT5 data folder found; start the terminal once, or use --install-dir"
    fi
    # With the terminal closed, trust whichever folder actually holds the EAs.
    if [ -d "$INSTALL_MQL5" ] && \
       [ "$(count_ea "$INSTALL_MQL5/Experts")" -gt "$(count_ea "$TARGET/Experts")" ]; then
      TARGET="$INSTALL_MQL5"
    fi
  fi
fi

# --- report and copy ---------------------------------------------------------
echo "Bottle : $BOTTLE"
echo "Source : $SRC"
echo "Target : C:\\${TARGET#"$DRIVE_C"/}"
echo
echo "Experts:"

# Merge, never wipe. That folder also holds the operator's other strategies
# (28 of them here); replacing it would delete them.
n=0
for f in "$SRC"/Experts/*; do
  [ -e "$f" ] || continue
  run cp -v "$f" "$TARGET/Experts/"
  n=$((n + 1))
done

echo "Include:"
# "$SRC/Include/." copies the contents, which is the entire point: copying the
# directory itself nests it one level too deep.
run mkdir -p "$TARGET/Experts" "$TARGET/Include"
run cp -rv "$SRC/Include/." "$TARGET/Include/"

echo
echo "Experts copied  : $n file"
echo "Include headers : $(find "$SRC/Include" -name '*.mqh' | wc -l)"
echo
echo "Next: MetaEditor -> MQL5/Experts -> LT_v3_2_H1.mq5 -> F7"
if [ "$DRY_RUN" -eq 1 ]; then echo "(dry run: nothing was written)"; fi
exit 0
