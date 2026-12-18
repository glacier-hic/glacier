#!/bin/bash
# release.sh [--pyglacier-only] [--upload] -- the Mac wheels of a GLACIER release (glacier-macos,
# pyglacier) from fresh clones.
#
#   PYTHON_BIN=<python 3.13 with pybind11 >= 3> TOOLS_BIN=<venv>/bin ./release.sh [--upload]
#   TOOLS_BIN=<venv>/bin ./release.sh --pyglacier-only [--upload]
#
# --pyglacier-only (from 1.1.0): a Python-only X.Y.Z release, on any OS. check_python_only.sh
# first: it stops when anything compiled changed since v$XSCAPE_VERSION (then: a full release).
# Then build_pyglacier.sh --lock: pyglacier $PYGLACIER_VERSION and a lock with the released
# glacier-macos $XSCAPE_VERSION; --upload makes GitHub release v$PYGLACIER_VERSION with the
# pyglacier wheel and a lock naming both wheels by URL (glacier-macos from v$XSCAPE_VERSION).
# The full release below:
#
# 1. refuses a modified glacier repository (this one)
# 2. a fresh clone of this repository's committed state into build/src/glacier and
#    `tools/glacier fetch` there: every component at its glacier.lock.toml commit, with the
#    EOS, iSS, LHAPDF and LBT data its post steps download (iSS's NEoS4D delta-f tables are
#    fetched again here when Dropbox served its preview page); then `tools/glacier status`
#    and `verify-data` (the data against data/checksums.toml), and a refusal of glacier's
#    production and example XMLs with tags X-SCAPE's main XML lacks (runJetscape would stop on
#    them: glacier and the X-SCAPE pin must move together, e.g. multi_hard's <extraHard>)
# 3. build_wheel.sh on that tree -> dist/
# 4. --upload: GitHub release v$XSCAPE_VERSION of $GITHUB_REPO (default: this repository,
#    glacier-hic/glacier; the js-contrib-era wheels, up to 1.9, stay on jhputschke/xscape-macos;
#    a pre-release for dev/rc versions) with the two wheels, its notes from release_notes/$XSCAPE_VERSION.md when that
#    exists (what's new), then the install commands, the components and BUILD_INFO.txt,
#    then a lock that names them by their release URLs (hash-checked), uploaded too
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
GLACIER_ROOT=$(cd "$HERE/../.." && pwd)
. "$HERE/versions.env"
. "$HERE/fno_requirements.sh"
UPLOAD=0; PYONLY=0
for a in "$@"; do
  case $a in
    --upload) UPLOAD=1 ;;
    --pyglacier-only) PYONLY=1 ;;
    *) echo "release.sh: unknown option $a" >&2; exit 2 ;;
  esac
done
TOOLS_BIN=${TOOLS_BIN:-}
UV=${TOOLS_BIN:+$TOOLS_BIN/}uv
PYTHON_BIN=${PYTHON_BIN:-python3}
SRC=$HERE/build/src
G=$SRC/glacier
X=$G/external/xscape
EP=$X/external_packages
REPO=${GITHUB_REPO:-glacier-hic/glacier}
TAG=v$XSCAPE_VERSION
PYTAG=cp${PYTHON_VERSION/./}

say() { printf '\n== %s\n' "$*"; }
glacier() { "$PYTHON_BIN" "$G/tools/glacier" "$@"; }

if [ -n "$(git -C "$GLACIER_ROOT" status --porcelain)" ] && [ -z "${ALLOW_DIRTY:-}" ]; then
  echo "the glacier repository has changes: commit them first (ALLOW_DIRTY=1 to test)" >&2
  exit 1
fi

if [ "$PYONLY" = 1 ]; then
  say "Python-only release: pyglacier $PYGLACIER_VERSION on glacier-macos $XSCAPE_VERSION"
  "$HERE/check_python_only.sh" "v$XSCAPE_VERSION" HEAD \
    || { echo "release.sh: a full release is needed (release.sh without --pyglacier-only)" >&2; exit 1; }
  [ "$PYGLACIER_VERSION" != "$XSCAPE_VERSION" ] \
    || { echo "release.sh: PYGLACIER_VERSION is still $XSCAPE_VERSION: set the patch release's in versions.env" >&2; exit 1; }
  rm -rf "$HERE/dist"
  TOOLS_BIN=$TOOLS_BIN PYTHON_BIN=$PYTHON_BIN "$HERE/build_pyglacier.sh" --lock
  [ "$UPLOAD" = 1 ] || exit 0
  PTAG=v$PYGLACIER_VERSION
  PWHL=$(cd "$HERE/dist" && ls pyglacier-*.whl)
  XWHL=glacier_macos-$XSCAPE_VERSION-$PYTAG-$PYTAG-macosx_${MACOSX_DEPLOYMENT_TARGET/./_}_arm64.whl
  case "$PYGLACIER_VERSION" in
    *dev*|*rc*|*a[0-9]*|*b[0-9]*) PRE=--prerelease; TITLE="GLACIER $PYGLACIER_VERSION (test)" ;;
    *) PRE=--latest; TITLE="GLACIER $PYGLACIER_VERSION" ;;
  esac
  {
    echo "A Python-only release: pyglacier $PYGLACIER_VERSION (with the production drivers, examples and tools) on the glacier-macos $XSCAPE_VERSION wheel of [v$XSCAPE_VERSION](https://github.com/$REPO/releases/tag/v$XSCAPE_VERSION), unchanged (nothing compiled changed: check_python_only.sh)."
    echo
    [ -f "$HERE/release_notes/$PYGLACIER_VERSION.md" ] && { cat "$HERE/release_notes/$PYGLACIER_VERSION.md"; echo; }
    echo "An installed $XSCAPE_VERSION environment updates in place:"
    echo '```bash'
    echo "curl -LO https://github.com/$REPO/releases/download/$PTAG/glacier-$PYGLACIER_VERSION-$PYTAG.lock.txt"
    echo "uv pip sync glacier-$PYGLACIER_VERSION-$PYTAG.lock.txt"
    echo "glacier-selftest"
    echo '```'
    echo "Then a new copy of the drivers: glacier-examples ~/glacier-work-$PYGLACIER_VERSION (an existing copy is never overwritten)."
  } > "$HERE/build/release_notes.md"
  gh release create "$PTAG" --repo "$REPO" $PRE --title "$TITLE" \
    --notes-file "$HERE/build/release_notes.md" "$HERE/dist/$PWHL"
  LOCK=$HERE/dist/release/glacier-$PYGLACIER_VERSION-$PYTAG.lock.txt
  mkdir -p "$HERE/dist/release"
  { printf 'glacier-macos @ %s/%s\npyglacier @ %s/%s\n' \
      "https://github.com/$REPO/releases/download/v$XSCAPE_VERSION" "$XWHL" \
      "https://github.com/$REPO/releases/download/$PTAG" "$PWHL"; fno_requirements; } \
    | MACOSX_DEPLOYMENT_TARGET=$MACOSX_DEPLOYMENT_TARGET "$UV" pip compile - --generate-hashes \
        --python-version "$PYTHON_VERSION" --python-platform aarch64-apple-darwin -o "$LOCK" -q
  gh release upload "$PTAG" --repo "$REPO" "$LOCK"
  echo "released: https://github.com/$REPO/releases/tag/$PTAG"
  exit 0
fi

if [ -n "${REUSE_SRC:-}" ] && [ -d "$X" ]; then
  say "sources from an earlier run ($G; REUSE_SRC), checked against the manifest"
else
  say "fresh sources from the manifest ($G)"
  rm -rf "$G"; mkdir -p "$SRC"
  git clone -q "$GLACIER_ROOT" "$G"
  glacier fetch > "$SRC/fetch.log" 2>&1 \
    || { tail -20 "$SRC/fetch.log" >&2; echo "tools/glacier fetch failed: $SRC/fetch.log" >&2; exit 1; }
fi
# iSS's NEoS4D delta-f tables: its download script gets Dropbox's preview page now; fetched
# again with dl=1 when their checksums do not match (packaging/fetch_iss_deltaf.sh)
"$GLACIER_ROOT/packaging/fetch_iss_deltaf.sh" "$EP/iSS"
say "checkouts and data against the manifest"
glacier status
glacier verify-data
XSCAPE_REF=$(glacier pin xscape); CONTRIB_REF=$(glacier pin glacier-contrib)
MUSIC4GPU_REF=$(glacier pin music4gpu); ISS_REF=$(glacier pin iss)
GLAUBER_REF=$(glacier pin mcglauber); FREESTREAM_REF=$(glacier pin freestream)
LBT_TABLES_COMMIT=$(glacier pin lbt-tables)
say "glacier's production and example XMLs against X-SCAPE's main XML"
(cd "$G" && git ls-files -z 'production/*.xml' 'examples/*.xml') \
  | "$PYTHON_BIN" -c '
import sys, xml.etree.ElementTree as ET
main, root = sys.argv[1], sys.argv[2]
known = {el.tag for el in ET.parse(main).getroot().iter()}
bad = []
for rel in sys.stdin.read().split("\0"):
    if not rel:
        continue
    stack = [(el, False) for el in ET.parse(f"{root}/{rel}").getroot()]
    while stack:
        el, custom = stack.pop()
        custom = custom or "CustomModule" in el.tag     # registered by Python modules
        if not custom and el.tag not in known:
            bad.append(f"{rel}: <{el.tag}>")
        stack += [(c, custom) for c in el]
if bad:
    sys.exit("tags the main XML lacks (X-SCAPE older than glacier?):\n  " + "\n  ".join(sorted(set(bad))))
print("all tags known")
' "$X/config/jetscape_main.xml" "$G"
LBT=$EP/LBT-tables            # unsplit by tools/glacier fetch at LBT_TABLES_COMMIT
GLACIER_REF=$(git -C "$G" rev-parse HEAD)
echo "glacier $GLACIER_REF"
for d in . external_packages/music4gpu external_packages/iSS \
         external_packages/3dMCGlauber external_packages/freestream-milne; do
  echo "$d $(git -C "$X/$d" rev-parse HEAD)"
done
echo "glacier-contrib $(git -C "$G/external/glacier-contrib" rev-parse HEAD)"

say "build (a clean build tree)"
rm -rf "$HERE/build/cmake"
XSCAPE_SRC=$X LBT_TABLES_DIR=$LBT LBT_TABLES_COMMIT=$LBT_TABLES_COMMIT "$HERE/build_wheel.sh"

[ "$UPLOAD" = 1 ] || exit 0

say "GitHub release $REPO $TAG"
XWHL=$(cd "$HERE/dist" && ls glacier_macos-*.whl); PWHL=$(cd "$HERE/dist" && ls pyglacier-*.whl)
# a pre-release only for dev/rc/alpha/beta versions (PEP 440), else the latest release
case "$XSCAPE_VERSION" in
  *dev*|*rc*|*a[0-9]*|*b[0-9]*) PRE=--prerelease; TITLE="GLACIER $XSCAPE_VERSION (test)";
    FIRST="Test build for Apple Silicon Macs, macOS 26 or later, Python $PYTHON_VERSION; not for production yet." ;;
  *) PRE=--latest; TITLE="GLACIER $XSCAPE_VERSION";
    FIRST="X-SCAPE with MUSIC on the Metal GPU for Apple Silicon Macs: macOS 26 or later, Python $PYTHON_VERSION, installed with uv." ;;
esac
XV=$(sed -n 's/.*XscapeVersion = "\([^"]*\)".*/\1/p' "$X/src/framework/Version.h")
JV=$(sed -n 's/.*JetScapeVersion = "\([^"]*\)".*/\1/p' "$X/src/framework/Version.h")
{
  echo "$FIRST"
  echo
  if [ -f "$HERE/release_notes/$XSCAPE_VERSION.md" ]; then
    cat "$HERE/release_notes/$XSCAPE_VERSION.md"
    echo
  fi
  echo "Step-by-step guide: https://github.com/$REPO/blob/$TAG/packaging/macos/README.md"
  echo
  echo "Components: X-SCAPE $XV (JETSCAPE $JV), branch contrib at ${XSCAPE_REF:0:8}; pyglacier $PYGLACIER_VERSION (glacier ${GLACIER_REF:0:7}); glacier-contrib ${CONTRIB_REF:0:7}; MUSIC4GPU ${MUSIC4GPU_REF:0:7}; iSS ${ISS_REF:0:7}; 3dMCGlauber ${GLAUBER_REF:0:7}; freestream-milne ${FREESTREAM_REF:0:7}; LBT tables ${LBT_TABLES_COMMIT:0:7}."
  echo
  echo '```bash'
  echo "curl -LO https://github.com/$REPO/releases/download/$TAG/glacier-$XSCAPE_VERSION-$PYTAG.lock.txt"
  echo "uv venv --managed-python ~/.venvs/glacier-$XSCAPE_VERSION --python $PYTHON_VERSION"
  echo "source ~/.venvs/glacier-$XSCAPE_VERSION/bin/activate"
  echo "uv pip sync glacier-$XSCAPE_VERSION-$PYTAG.lock.txt"
  echo "glacier-fetch-data lbt && glacier-selftest"
  echo "glacier-examples ~/glacier-work && glacier-utils ~/glacier-work/utils"
  echo '```'
  echo
  echo "Built from:"
  echo '```'
  sed -n '2,$p' "$HERE/build/stage/xscape/share/xscape/BUILD_INFO.txt"
  echo '```'
} > "$HERE/build/release_notes.md"
gh release create "$TAG" --repo "$REPO" $PRE --title "$TITLE" \
  --notes-file "$HERE/build/release_notes.md" "$HERE/dist/$XWHL" "$HERE/dist/$PWHL"
BASE=https://github.com/$REPO/releases/download/$TAG
LOCK=$HERE/dist/release/glacier-$XSCAPE_VERSION-$PYTAG.lock.txt
mkdir -p "$HERE/dist/release"
{ printf 'glacier-macos @ %s/%s\npyglacier @ %s/%s\n' "$BASE" "$XWHL" "$BASE" "$PWHL"; fno_requirements; } \
  | MACOSX_DEPLOYMENT_TARGET=$MACOSX_DEPLOYMENT_TARGET "$UV" pip compile - --generate-hashes \
      --python-version "$PYTHON_VERSION" --python-platform aarch64-apple-darwin -o "$LOCK" -q
gh release upload "$TAG" --repo "$REPO" "$LOCK"
echo "released: https://github.com/$REPO/releases/tag/$TAG"
