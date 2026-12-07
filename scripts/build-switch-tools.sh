#!/usr/bin/env bash
# Builds the two devkitPro switch-tools the NSP packer needs (npdmtool,
# nacptool) from switchbrew's source and drops them in external/bin. On Linux
# the release's `switch` job takes them from the devkitPro container instead;
# this is for a native-Windows build (MSYS2/MinGW), where there is no
# devkitPro install, so that build-toolkit.py finds them in external/bin.
#
# Needs git, autoconf, automake, libtool, make and a C compiler on the PATH
# (MSYS2: pacman -S git autoconf automake libtool make mingw-w64-x86_64-gcc).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) EXE=".exe" ;;
    *) EXE="" ;;
esac

URL="${O2N_SWITCH_TOOLS_URL:-https://github.com/switchbrew/switch-tools}"
# A pinned commit for a reproducible build; override with O2N_SWITCH_TOOLS_REF.
REF="${O2N_SWITCH_TOOLS_REF:-v1.13.1}"
SRC="$ROOT/external/switch-tools-src"
BINDIR="$ROOT/external/bin"
mkdir -p "$BINDIR"

for t in git autoreconf make cc; do
    command -v "$t" >/dev/null 2>&1 || { echo "switch-tools: $t is required" >&2; exit 1; }
done

if [ ! -d "$SRC/.git" ]; then
    git clone --quiet "$URL" "$SRC"
fi
git -C "$SRC" fetch --quiet --tags origin
git -C "$SRC" checkout --quiet --force "$REF"

( cd "$SRC"
  [ -x ./configure ] || ./autogen.sh 2>/dev/null || autoreconf -i
  ./configure
  make -j"$(nproc 2>/dev/null || echo 2)" )

got=0
for t in npdmtool nacptool; do
    out="$(find "$SRC" -name "$t$EXE" -type f -print -quit)"
    [ -n "$out" ] || out="$(find "$SRC" -name "$t" -type f -print -quit)"
    if [ -z "$out" ]; then
        echo "switch-tools: $t was not built" >&2
        exit 1
    fi
    cp "$out" "$BINDIR/$t$EXE"
    echo "switch-tools: built $BINDIR/$t$EXE"
    got=$((got + 1))
done
[ "$got" = 2 ] || { echo "switch-tools: expected 2 tools" >&2; exit 1; }
