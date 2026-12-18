#!/bin/bash
# build_pyglacier.sh [--lock] -- the pyglacier wheel (pure Python, any OS): glacier's python/
# with the production drivers, examples and tools as pyglacier/_tree (from 1.1.0).
#
#   TOOLS_BIN=<venv>/bin ./build_pyglacier.sh             # -> dist/pyglacier-<ver>-py3-none-any.whl
#   TOOLS_BIN=<venv>/bin ./build_pyglacier.sh --lock      # + glacier-macos $XSCAPE_VERSION from its
#                                                         #   GitHub release, and a lock of the two
#
# build_wheel.sh runs it (step 5) for a full release.  On its own it makes a Python-only
# release (release.sh --pyglacier-only): pyglacier $PYGLACIER_VERSION on top of the glacier-macos
# wheel $XSCAPE_VERSION already released, whose Requires-Dist accepts every pyglacier of its
# X.Y (build_wheel.sh).  --lock downloads that wheel into dist/ (BASE_WHEEL=<file>: use this one)
# and writes dist/glacier-$PYGLACIER_VERSION-cp313.lock.txt, which test_wheel.sh installs.
#
# The checkout must be at tag v$PYGLACIER_VERSION (PYGLACIER_UNTAGGED=1: build anyway, a test).
# Only tracked files go in: python/ is copied to build/pyglacier_src, and
# ../stage_pyglacier_tree.py adds production/, examples/ and tools/ (as utils/) there.
# Tools: uv (TOOLS_BIN), git, python3.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
GLACIER_ROOT=${GLACIER_ROOT:-$(cd "$HERE/../.." && pwd)}
. "$HERE/versions.env"
TOOLS_BIN=${TOOLS_BIN:-}
UV=${TOOLS_BIN:+$TOOLS_BIN/}uv
PYTHON_BIN=${PYTHON_BIN:-python3}
DIST=${DIST:-$HERE/dist}
SRC=$HERE/build/pyglacier_src
REPO=${GITHUB_REPO:-glacier-hic/glacier}
PYTAG=cp${PYTHON_VERSION/./}
LOCK=0; [ "${1:-}" = "--lock" ] && LOCK=1

say() { printf '\n== %s\n' "$*"; }

tagc=$(git -C "$GLACIER_ROOT" rev-parse -q --verify "refs/tags/v$PYGLACIER_VERSION^{commit}" || true)
if [ "$tagc" != "$(git -C "$GLACIER_ROOT" rev-parse HEAD)" ] && [ "${PYGLACIER_UNTAGGED:-0}" != 1 ]; then
  echo "glacier $(git -C "$GLACIER_ROOT" rev-parse --short HEAD) is not tag v$PYGLACIER_VERSION${tagc:+ (${tagc:0:7})}:" \
       "tag the release first (PYGLACIER_UNTAGGED=1 to test)" >&2
  exit 1
fi
# glacier-macos X.Y.* takes every pyglacier X.Y.*: the two must share X.Y
xy() { echo "$1" | sed -E 's/^([0-9]+\.[0-9]+).*/\1/'; }
[ "$(xy "$PYGLACIER_VERSION")" = "$(xy "$XSCAPE_VERSION")" ] \
  || { echo "pyglacier $PYGLACIER_VERSION and glacier-macos $XSCAPE_VERSION are not the same X.Y" >&2; exit 1; }

say "pyglacier $PYGLACIER_VERSION: python/ + production/, examples/, tools/ -> $SRC"
rm -rf "$SRC"; mkdir -p "$SRC" "$DIST"
(cd "$GLACIER_ROOT/python" && git ls-files -z . | tar --null -T - -cf -) | tar -C "$SRC" -xf -
# a setuptools build/ in the copy would be built instead of the sources (its files are newer
# than or as new as theirs): a stale python/build/ was tracked from v1.1.0 to 1.2.0
rm -rf "$SRC/build"
"$PYTHON_BIN" "$GLACIER_ROOT/packaging/stage_pyglacier_tree.py" "$GLACIER_ROOT" "$SRC/pyglacier"
# tracked files only, so nothing local (a credentials file in remote_transfer/) comes along;
# and no key that was committed by mistake either
if grep -rlE '"private_key"|BEGIN [A-Z ]*PRIVATE KEY' "$SRC/pyglacier/_tree"; then
  echo "a file above holds a private key: not shipped" >&2; exit 1
fi
rm -f "$DIST"/pyglacier-*.whl
# the copy sits inside this repository (setuptools-scm would read its state): fix the version
SETUPTOOLS_SCM_PRETEND_VERSION_FOR_PYGLACIER=$PYGLACIER_VERSION \
  "$UV" build --wheel --out-dir "$DIST" "$SRC" > "$HERE/build/pyglacier_build.log" 2>&1 \
  || { tail -20 "$HERE/build/pyglacier_build.log" >&2; exit 1; }
WHL=$(ls "$DIST"/pyglacier-*.whl)
files=$(unzip -Z1 "$WHL")
echo "$files" | grep -q "^pyglacier-$PYGLACIER_VERSION.dist-info/" \
  || { echo "the pyglacier wheel is not version $PYGLACIER_VERSION: $WHL" >&2; exit 1; }
# the jetscape shim comes with it; a compiled core never (that is glacier-macos's)
echo "$files" | grep -q '^jetscape/__init__.py$' || { echo "the pyglacier wheel has no jetscape shim" >&2; exit 1; }
if echo "$files" | grep -E '\.(so|dylib)$' > /dev/null; then
  echo "the pyglacier wheel contains a compiled core" >&2; exit 1
fi
# the drivers, examples and tools pyglacier.paths finds there
for f in production/prod_jet/run_prod_jet.py production/common/hadronize.py production/config \
         examples/pythonic utils/jobmon.py utils/container/image_check.py BUILD_INFO.txt; do
  echo "$files" | grep -q "^pyglacier/_tree/$f" || { echo "the pyglacier wheel lacks _tree/$f" >&2; exit 1; }
done
if echo "$files" | grep -E '^pyglacier/_tree/utils/(glacier|gate\.py|presets\.toml)$' > /dev/null; then
  echo "the pyglacier wheel ships glacier's own tools" >&2; exit 1
fi
echo "$WHL: $(echo "$files" | grep -c '^pyglacier/_tree/') files in pyglacier/_tree"

[ "$LOCK" = 1 ] || exit 0

say "glacier-macos $XSCAPE_VERSION (released) and the lock"
XWHL=glacier_macos-$XSCAPE_VERSION-$PYTAG-$PYTAG-macosx_${MACOSX_DEPLOYMENT_TARGET/./_}_arm64.whl
if [ -n "${BASE_WHEEL:-}" ]; then
  cp "$BASE_WHEEL" "$DIST/"
elif [ ! -f "$DIST/$XWHL" ]; then
  curl -fL -o "$DIST/$XWHL" "https://github.com/$REPO/releases/download/v$XSCAPE_VERSION/$XWHL" \
    || { echo "no $XWHL in release v$XSCAPE_VERSION of $REPO (BASE_WHEEL=<file> to give it)" >&2; exit 1; }
fi
. "$HERE/fno_requirements.sh"
{ printf 'glacier-macos==%s\npyglacier==%s\n' "$XSCAPE_VERSION" "$PYGLACIER_VERSION"; fno_requirements; } \
  | MACOSX_DEPLOYMENT_TARGET=$MACOSX_DEPLOYMENT_TARGET "$UV" pip compile - --find-links "$DIST" \
      --generate-hashes --python-version "$PYTHON_VERSION" --python-platform aarch64-apple-darwin \
      -o "$DIST/glacier-$PYGLACIER_VERSION-$PYTAG.lock.txt" -q
ls -la "$DIST"
