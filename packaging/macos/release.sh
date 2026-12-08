#!/bin/bash
# release.sh [--upload] -- rollout step 3: the xscape release from fresh clones.
#
#   PYTHON_BIN=<python 3.13 with pybind11 >= 3> TOOLS_BIN=<venv>/bin ./release.sh [--upload]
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
#    jhputschke/glacier; the js-contrib-era wheels, up to 1.9, stay on jhputschke/xscape-macos;
#    a pre-release for dev/rc versions) with the two wheels, its notes from release_notes/$XSCAPE_VERSION.md when that
#    exists (what's new), then the install commands, the components and BUILD_INFO.txt,
#    then a lock that names them by their release URLs (hash-checked), uploaded too
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
GLACIER_ROOT=$(cd "$HERE/../.." && pwd)
. "$HERE/versions.env"
UPLOAD=0; [ "${1:-}" = "--upload" ] && UPLOAD=1
TOOLS_BIN=${TOOLS_BIN:-}
UV=${TOOLS_BIN:+$TOOLS_BIN/}uv
PYTHON_BIN=${PYTHON_BIN:-python3}
SRC=$HERE/build/src
G=$SRC/glacier
X=$G/external/xscape
EP=$X/external_packages
REPO=${GITHUB_REPO:-jhputschke/glacier}
TAG=v$XSCAPE_VERSION
PYTAG=cp${PYTHON_VERSION/./}

say() { printf '\n== %s\n' "$*"; }
glacier() { "$PYTHON_BIN" "$G/tools/glacier" "$@"; }

if [ -n "$(git -C "$GLACIER_ROOT" status --porcelain)" ] && [ -z "${ALLOW_DIRTY:-}" ]; then
  echo "the glacier repository has changes: commit them first (ALLOW_DIRTY=1 to test)" >&2
  exit 1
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
# iSS's iSS_tables/deltaf_tables/urqmd/download_NEoS4D_deltafCoeffs.sh asks Dropbox with dl=0,
# which now returns Dropbox's preview page (HTML), not the archive, and its two tables go
# missing (2026-11-02). Fetched here with dl=1 instead, checked against the tables of 0.1.0.
DELTAF=$EP/iSS/iSS_tables/deltaf_tables/urqmd
DELTAF_URL='https://www.dropbox.com/scl/fi/3n8v1sgwuin72oh61uruz/NEoS4D_deltafCoeffs.tar.gz?rlkey=gvh94axcrszee2hb42woru82t&dl=1'
DELTAF_SHA="cf08dc0da513762d0a74b150d60ff2d6bee720189f8bfe62af4b91252cb8294b  NEoS4D_22mom_deltafCoeff.bin
33a562ac8f0cee2e027a37f2f0ca069499e870b2b6906e07e760644d2ebfd1e4  NEoS4D_CE_deltafCoeff.bin"
if ! (cd "$DELTAF" && echo "$DELTAF_SHA" | shasum -a 256 -c --status 2>/dev/null); then
  say "iSS's NEoS4D delta-f tables (Dropbox, dl=1)"
  curl -fsSL "$DELTAF_URL" | tar -xzf - -C "$DELTAF"
  (cd "$DELTAF" && echo "$DELTAF_SHA" | shasum -a 256 -c) \
    || { echo "iSS's NEoS4D delta-f tables: checksums differ" >&2; exit 1; }
fi
say "checkouts and data against the manifest"
glacier status
glacier verify-data
XSCAPE_REF=$(glacier pin xscape); JS_CONTRIB_REF=$(glacier pin js-contrib)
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
for d in . external_packages/js-contrib external_packages/music4gpu external_packages/iSS \
         external_packages/3dMCGlauber external_packages/freestream-milne; do
  echo "$d $(git -C "$X/$d" rev-parse HEAD)"
done

say "build (a clean build tree)"
rm -rf "$HERE/build/cmake"
XSCAPE_SRC=$X LBT_TABLES_DIR=$LBT LBT_TABLES_COMMIT=$LBT_TABLES_COMMIT "$HERE/build_wheel.sh"

[ "$UPLOAD" = 1 ] || exit 0

say "GitHub release $REPO $TAG"
XWHL=$(cd "$HERE/dist" && ls xscape-*.whl); PWHL=$(cd "$HERE/dist" && ls pyglacier-*.whl)
# a pre-release only for dev/rc/alpha/beta versions (PEP 440), else the latest release
case "$XSCAPE_VERSION" in
  *dev*|*rc*|*a[0-9]*|*b[0-9]*) PRE=--prerelease; TITLE="xscape $XSCAPE_VERSION (test)";
    FIRST="Test build for Apple Silicon Macs, macOS 26 or later, Python $PYTHON_VERSION; not for production yet." ;;
  *) PRE=--latest; TITLE="xscape $XSCAPE_VERSION";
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
  echo "Components: X-SCAPE $XV (JETSCAPE $JV), branch contrib at ${XSCAPE_REF:0:8}; pyglacier $PYGLACIER_VERSION (glacier ${GLACIER_REF:0:7}); js-contrib ${JS_CONTRIB_REF:0:7}; MUSIC4GPU ${MUSIC4GPU_REF:0:7}; iSS ${ISS_REF:0:7}; 3dMCGlauber ${GLAUBER_REF:0:7}; freestream-milne ${FREESTREAM_REF:0:7}; LBT tables ${LBT_TABLES_COMMIT:0:7}."
  echo
  echo '```bash'
  echo "curl -LO https://github.com/$REPO/releases/download/$TAG/xscape-$XSCAPE_VERSION-$PYTAG.lock.txt"
  echo "uv venv --managed-python ~/.venvs/xscape-$XSCAPE_VERSION --python $PYTHON_VERSION"
  echo "source ~/.venvs/xscape-$XSCAPE_VERSION/bin/activate"
  echo "uv pip sync xscape-$XSCAPE_VERSION-$PYTAG.lock.txt"
  echo "xscape-fetch-data lbt && xscape-selftest"
  echo "xscape-examples ~/xscape && xscape-utils ~/xscape/utils"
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
LOCK=$HERE/dist/release/xscape-$XSCAPE_VERSION-$PYTAG.lock.txt
mkdir -p "$HERE/dist/release"
printf 'xscape @ %s/%s\npyglacier @ %s/%s\n' "$BASE" "$XWHL" "$BASE" "$PWHL" \
  | MACOSX_DEPLOYMENT_TARGET=$MACOSX_DEPLOYMENT_TARGET "$UV" pip compile - --generate-hashes \
      --python-version "$PYTHON_VERSION" --python-platform aarch64-apple-darwin -o "$LOCK" -q
gh release upload "$TAG" --repo "$REPO" "$LOCK"
echo "released: https://github.com/$REPO/releases/tag/$TAG"
