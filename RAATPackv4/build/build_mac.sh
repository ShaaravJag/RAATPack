#!/bin/bash
# Makes dist/RAATPack4.app, a program that opens with a double click and needs no Python.
#
#   ./build/build_mac.sh
#
# It is for Macs with the same kind of processor as this one, and macOS 14 or newer.
# Set PYTHON to use a certain Python 3.12.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$HERE/../backend"
FRONTEND="$HERE/../frontend"
APP="$HERE/dist/RAATPack4.app"
OLDEST_MAC=14

say() { printf '\n%s\n' "$*"; }
die() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = "Darwin" ] || die "A Mac app can only be made on a Mac."
command -v npm >/dev/null || die "Node is needed for the screens: https://nodejs.org"

say "1. Finding a Python that also works on older Macs"
# The program carries its Python along. Homebrew's is only made for the macOS it was installed on, so an app with it opens on no older Mac.
fits() { "$1" -c "import sys, sysconfig; sys.exit(not (sys.version_info[:2] == (3, 12) and float(sysconfig.get_config_var('MACOSX_DEPLOYMENT_TARGET')) <= $OLDEST_MAC))" 2>/dev/null; }
FOUND=""
for candidate in "${PYTHON:-}" "$HOME"/.local/share/uv/python/cpython-3.12*/bin/python3.12 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 python3.12; do
  if [ -n "$candidate" ] && fits "$candidate"; then FOUND="$candidate"; break; fi
done
[ -n "$FOUND" ] || die "No Python 3.12 here is made for macOS $OLDEST_MAC. Get one with 'uv python install 3.12' or from python.org, or set PYTHON."
"$FOUND" -c "import sys, sysconfig; print('   ', sys.executable, sys.version.split()[0], 'for macOS', sysconfig.get_config_var('MACOSX_DEPLOYMENT_TARGET'), 'and newer')"

say "2. Installing the exact library versions"
PY="$HERE/.venv/bin/python"
if [ ! -x "$PY" ] || ! fits "$PY"; then rm -rf "$HERE/.venv"; "$FOUND" -m venv "$HERE/.venv"; fi
"$PY" -m pip install --quiet --disable-pip-version-check -r "$BACKEND/requirements.lock" -r "$HERE/requirements-build.txt"

say "3. Comparing the calculations with version 3, with this Python and these libraries"
(cd "$BACKEND" && "$PY" -B -m scripts.verify_engine | tail -3)

say "4. Making the screens"
# Not in frontend/dist, because a version 4 that is running from the project shows what is in there.
[ -d "$FRONTEND/node_modules" ] || (cd "$FRONTEND" && npm ci)
(cd "$FRONTEND" && npm run build --silent -- --outDir "$HERE/build/screens" --emptyOutDir --logLevel warn)

say "5. Making the app"
rm -rf "$APP" "$HERE/dist/RAATPack4"
(cd "$HERE" && "$PY" -m PyInstaller --noconfirm --clean --log-level WARN raatpack4.spec)
rm -rf "$HERE/dist/RAATPack4"                            # the same files again, not as an app
[ -d "$APP" ] || die "There is no app."

say "6. Checking the app"
"$PY" -B - "$APP" "$OLDEST_MAC" <<'CHECK' || die "Parts of the app need a newer macOS than $OLDEST_MAC."
import sys
from pathlib import Path
from macholib.MachO import MachO
from macholib.mach_o import LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX
oldest, needs = int(sys.argv[2]), {}
for file in Path(sys.argv[1]).rglob("*"):
    if file.is_symlink() or not file.is_file() or file.open("rb").read(4) not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
        continue
    for part in MachO(str(file)).headers:
        for load, command, _ in part.commands:
            if load.cmd in (LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX):
                version = command.minos if load.cmd == LC_BUILD_VERSION else command.version
                needs[file] = max(needs.get(file, 0), int(version) >> 16)
wrong = [f"    {f.name} needs macOS {n}" for f, n in needs.items() if n > oldest]
print("\n".join(wrong) or f"    ok  all {len(needs)} parts of the program work on macOS {oldest}")
sys.exit(bool(wrong) or len(needs) < 100)
CHECK
"$PY" -B -W ignore "$HERE/check_app.py" "$APP/Contents/MacOS/RAATPack4"
codesign --verify --deep --strict "$APP" || die "Something in the app changed after it was made."
echo "    ok  running it changed nothing in the app"

say "Done: $APP ($(du -sh "$APP" | cut -f1 | tr -d ' '))"
echo "It is not signed by a registered developer. On another Mac, the first start needs System Settings > Privacy & Security > Open Anyway."
