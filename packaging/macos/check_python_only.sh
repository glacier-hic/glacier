#!/bin/bash
# check_python_only.sh [BASE [REV]] -- may REV (default HEAD) be released as pyglacier alone, on
# top of the glacier-macos wheel of BASE (default v$XSCAPE_VERSION from versions.env)?
#
#   ./check_python_only.sh                 # exit 0: Python-only is enough
#   ./check_python_only.sh v1.1.0 v1.1.1   # exit 1: a new glacier-macos wheel is needed (the
#                                          #         paths that need it are listed)
#
# A new compiled wheel is needed when anything that goes into glacier-macos changed since BASE:
#   glacier.lock.toml                X-SCAPE, MUSIC4GPU, iSS, the other components, the LBT tables
#                                    (compared component by component: glacier-contrib, pure
#                                    Python and pip-installed, and the test fixture
#                                    glacier-analysis are not in the wheel and do not count)
#   data/                            the checksums of the components' data
#   python/src/, python/CMakeLists.txt   the pyjetscape_core bindings
#   packaging/macos/src/, build_wheel.sh  the wheel's own package and its build
#   packaging/fetch_iss_deltaf.sh    data the wheel ships
#   versions.env                     XSCAPE_VERSION, PYTHON_VERSION, MACOSX_DEPLOYMENT_TARGET
#                                    (PYGLACIER_VERSION is what a Python-only release changes)
# release.sh --pyglacier-only runs it and stops on exit 1; a CI job can run it to decide
# whether a Mac build is needed.  Everything else (python/pyglacier, production/, examples/,
# tools/, docs) goes out with the pyglacier wheel.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
GLACIER_ROOT=$(cd "$HERE/../.." && pwd)
. "$HERE/versions.env"
# --image: also the production image's own files (GLACIER 1.3 on, for glacier-overlay): its
# Dockerfile (the conda packages), python/pyproject.toml (the pip packages: its extras) and the
# image's scripts in packaging/container/. A patch that changes one of them needs new images;
# an overlay (newer Python code in an existing image of the same X.Y) is enough otherwise.
IMAGE=0
if [ "${1:-}" = "--image" ]; then IMAGE=1; shift; fi
BASE=${1:-v$XSCAPE_VERSION}
REV=${2:-HEAD}
git -C "$GLACIER_ROOT" rev-parse -q --verify "$BASE^{commit}" > /dev/null \
  || { echo "check_python_only: $BASE is not a commit or tag here (git fetch --tags?)" >&2; exit 2; }

COMPILED=(data python/src python/CMakeLists.txt packaging/macos/src
          packaging/macos/build_wheel.sh packaging/fetch_iss_deltaf.sh)
changed=$(git -C "$GLACIER_ROOT" diff --name-only "$BASE" "$REV" -- "${COMPILED[@]}")
if [ "$IMAGE" = 1 ]; then
  img=$(git -C "$GLACIER_ROOT" diff --name-only "$BASE" "$REV" -- packaging/container/Dockerfile.prod \
          python/pyproject.toml packaging/container | grep -vE '\.md$' || true)
  [ -z "$img" ] || changed+=$'\n'"$img"
fi
# glacier.lock.toml: every component built into the wheel, and the manifest's other keys
lock_changes=$(python3 - "$GLACIER_ROOT" "$BASE" "$REV" <<'PY'
import subprocess, sys, tomllib
root, base, rev = sys.argv[1:]
NOT_IN_WHEEL = {"glacier-contrib", "js-contrib", "glacier-analysis", "js-analysis"}
def text(ref):
    out = subprocess.run(["git", "-C", root, "show", f"{ref}:glacier.lock.toml"],
                         capture_output=True, text=True)
    return out.stdout if out.returncode == 0 else ""
ta, tb = text(base), text(rev)
try:
    a, b = tomllib.loads(ta), tomllib.loads(tb)
except tomllib.TOMLDecodeError:                  # not a manifest: any change counts
    if ta != tb:
        print("glacier.lock.toml")
    sys.exit(0)
ca, cb = a.pop("components", {}), b.pop("components", {})
for name in sorted((set(ca) | set(cb)) - NOT_IN_WHEEL):
    if ca.get(name) != cb.get(name):
        print(f"glacier.lock.toml: component {name}")
if a != b:
    print("glacier.lock.toml: its settings outside the components")
PY
) || lock_changes="glacier.lock.toml (could not be compared)"
[ -z "$lock_changes" ] || changed+=$'\n'"$lock_changes"
# versions.env: only the compiled wheel's own settings count
envval() { git -C "$GLACIER_ROOT" show "$1:packaging/macos/versions.env" 2>/dev/null \
             | sed -n "s/^$2=\([^ #]*\).*/\1/p"; }
for k in XSCAPE_VERSION PYTHON_VERSION MACOSX_DEPLOYMENT_TARGET; do
  if [ "$(envval "$BASE" $k)" != "$(envval "$REV" $k)" ]; then
    changed+=$'\n'"packaging/macos/versions.env: $k $(envval "$BASE" $k) -> $(envval "$REV" $k)"
  fi
done
changed=$(echo "$changed" | sed '/^$/d')

if [ -n "$changed" ]; then
  what="a new glacier-macos wheel (build_wheel.sh / release.sh)"
  [ "$IMAGE" = 1 ] && what="a new glacier-macos wheel and new images (an overlay is not enough)"
  echo "check_python_only: $REV needs $what: changed since $BASE:"
  echo "$changed" | sed 's/^/  /'
  exit 1
fi
echo "check_python_only: $REV changes nothing compiled since $BASE: pyglacier alone is enough"
