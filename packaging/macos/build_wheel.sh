#!/bin/bash
# build_wheel.sh -- build the glacier-macos wheel (macOS arm64, Metal) and the pyglacier wheel.
#
#   ./build_wheel.sh                                   # the tree tools/glacier fetch made
#   XSCAPE_SRC=~/JetScape/X-SCAPE ./build_wheel.sh     # another X-SCAPE tree
#
# XSCAPE_SRC: an X-SCAPE tree with its external packages, js-contrib and freestream-milne
# included; default: this repository's external/xscape, as `tools/glacier fetch` lays it out
# from glacier.lock.toml (release.sh makes a fresh one).  The versions come from versions.env,
# the LBT tables' commit from the manifest.  LBT_TABLES_DIR: the LBT tables the checksums come from (default: the checkout's).  The checkout is built in build/cmake (its own build_* trees are not touched;
# pyglacier's core goes to build/cmake/pyglacier, not into the checkout).  Steps:
#   1. CMake: USE_METAL, USE_ROOT=OFF, USE_FREESTREAM (2+1D: TRENTo + free streaming + MUSIC),
#      macOS $MACOSX_DEPLOYMENT_TARGET, pyglacier's core (glacier's python/, built in the tree)
#   2. cmake --install --component xscape_runtime into build/stage/xscape
#   3. the xscape package, freestream_input, Pythia's xmldoc + pdfdata, glacier's production/,
#      examples/ and tools/ (as utils/), BUILD_INFO.txt,
#      the LBT tables' checksums
#   4. wheel pack, then delocate-wheel (the Homebrew libraries into the wheel)
#   5. the pyglacier wheel (pure Python, from glacier's python/)
#   6. a hashed lock: uv pip compile
# Tools: python3 $PYTHON_VERSION with pybind11 >= 3 (PYTHON_BIN), uv, delocate-wheel and
# the wheel package (TOOLS_BIN: a venv's bin with them).  Homebrew: gsl, boost, hdf5,
# pythia, libomp.  Xcode with the Metal toolchain.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
GLACIER_ROOT=$(cd "$HERE/../.." && pwd)
. "$HERE/versions.env"
XSCAPE_SRC=${XSCAPE_SRC:-$GLACIER_ROOT/external/xscape}
[ -d "$XSCAPE_SRC/external_packages" ] \
  || { echo "$XSCAPE_SRC is not an X-SCAPE tree: run tools/glacier fetch, or set XSCAPE_SRC" >&2; exit 1; }
XSCAPE_SRC=$(cd "$XSCAPE_SRC" && pwd)
PYTHON_BIN=${PYTHON_BIN:-python3}
LBT_TABLES_COMMIT=${LBT_TABLES_COMMIT:-$("$PYTHON_BIN" "$GLACIER_ROOT/tools/glacier" pin lbt-tables)}
TOOLS_BIN=${TOOLS_BIN:-}
UV=${TOOLS_BIN:+$TOOLS_BIN/}uv
DELOCATE=${TOOLS_BIN:+$TOOLS_BIN/}delocate-wheel
LISTDEPS=${TOOLS_BIN:+$TOOLS_BIN/}delocate-listdeps
WHEELPY=${TOOLS_BIN:+$TOOLS_BIN/}python
BUILD=$HERE/build/cmake
STAGE=$HERE/build/stage
DIST=$HERE/dist
PYG=$GLACIER_ROOT/python
PYTAG=cp${PYTHON_VERSION/./}
JOBS=${JOBS:-$(sysctl -n hw.ncpu)}

say() { printf '\n== %s\n' "$*"; }

[ -f "$XSCAPE_SRC/external_packages/freestream-milne/src/FreestreamMilne.cpp" ] \
  || { echo "$XSCAPE_SRC/external_packages/freestream-milne is missing: run tools/glacier fetch" >&2; exit 1; }
pyver=$("$PYTHON_BIN" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
[ "$pyver" = "$PYTHON_VERSION" ] || { echo "PYTHON_BIN is Python $pyver, need $PYTHON_VERSION" >&2; exit 1; }
# pyglacier's version: glacier's release tag vX.Y.Z (setuptools-scm reads it from this
# repository): the checkout must be at the commit of tag v$PYGLACIER_VERSION
# (PYGLACIER_UNTAGGED=1: build it under that version anyway, for a test).
tagc=$(git -C "$GLACIER_ROOT" rev-parse -q --verify "refs/tags/v$PYGLACIER_VERSION^{commit}" || true)
if [ "$tagc" != "$(git -C "$GLACIER_ROOT" rev-parse HEAD)" ] && [ "${PYGLACIER_UNTAGGED:-0}" != 1 ]; then
  echo "glacier $(git -C "$GLACIER_ROOT" rev-parse --short HEAD) is not tag v$PYGLACIER_VERSION${tagc:+ (${tagc:0:7})}:" \
       "tag the release first (PYGLACIER_UNTAGGED=1 to test)" >&2
  exit 1
fi

# one version for the stack: the xscape wheel's is GLACIER's release, PYGLACIER_VERSION,
# + .postN for a packaging fix, .devN / rcN for a test build
pv=${PYGLACIER_VERSION//./\\.}
echo "$XSCAPE_VERSION" | grep -Eq "^${pv}(\.post[0-9]+|\.dev[0-9]+|rc[0-9]+)?$" \
  || { echo "XSCAPE_VERSION $XSCAPE_VERSION is not GLACIER's release $PYGLACIER_VERSION (+ .postN/.devN/rcN)" >&2; exit 1; }

say "1. configure and build ($BUILD)"
mkdir -p "$HERE/build"
# a build tree configured for another source tree can't be reused
if [ -f "$BUILD/CMakeCache.txt" ] && ! grep -qx "CMAKE_HOME_DIRECTORY:INTERNAL=$XSCAPE_SRC" "$BUILD/CMakeCache.txt"; then
  rm -rf "$BUILD"
fi
cmake -S "$XSCAPE_SRC" -B "$BUILD" -Wno-dev \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_DEPLOYMENT_TARGET="$MACOSX_DEPLOYMENT_TARGET" \
  -DUSE_METAL=ON -DUSE_ROOT=OFF -DUSE_MUSIC=ON -DUSE_ISS=ON -DUSE_3DGlauber=ON -DUSE_FREESTREAM=ON \
  -DUSE_JS_CONTRIB=OFF -DUSE_JS_PYJETSCAPE=OFF -DUSE_JS_FNO_HYDRO=OFF -DUSE_SMASH=OFF \
  -DPython3_EXECUTABLE="$(command -v "$PYTHON_BIN")" \
  -DPYGLACIER_SOURCE_DIR="$PYG" \
  -DPYJETSCAPE_CORE_OUTPUT_DIR="$BUILD/pyglacier" -DPYJETSCAPE_INSTALL_DIR=. \
  -DCMAKE_INSTALL_PREFIX=/xscape-not-installed > "$HERE/build/configure.log"
# (the prefix is baked into libJetScape as its fallback data folder: a path that exists on
#  no Mac, not the staging folder, so an installed copy never reads the build machine's files;
#  the install goes to the stage with --prefix)
cmake --build "$BUILD" -j "$JOBS" > "$HERE/build/build.log"

say "2. install component xscape_runtime"
rm -rf "$STAGE"
cmake --install "$BUILD" --component xscape_runtime --prefix "$STAGE/xscape" > "$HERE/build/install.log"
PKG=$STAGE/xscape
TREE=$PKG/share/xscape
# 3dMCGlauber reads LHAPDF's data (share/); its library, headers and tools are not needed
rm -rf "$TREE/LHAPDF_Lib/bin" "$TREE/LHAPDF_Lib/include" "$TREE/LHAPDF_Lib/lib"
# data the external packages download (a failed download leaves it out quietly)
for f in iSS_tables/deltaf_tables/urqmd/NEoS4D_22mom_deltafCoeff.bin \
         iSS_tables/deltaf_tables/urqmd/NEoS4D_CE_deltafCoeff.bin \
         EOS/hotQCD/hrg_hotqcd_eos_binary.dat; do
  [ -s "$TREE/$f" ] || { echo "$TREE/$f is missing: a download of get_*.sh failed" >&2; exit 1; }
done
# freestream-milne's input file: FreestreamMilne reads ./freestream_input and silently takes
# built-in defaults without it; run_in_workdir.sh and pyglacier.workdir link it from the data
# folder into each job's directory.  X-SCAPE's install rules don't ship it (only its build
# tree gets a copy), so it is added here.
if [ ! -s "$TREE/freestream_input" ]; then
  cp "$XSCAPE_SRC/examples/test_freestream_files/freestream_input" "$TREE/freestream_input"
fi

say "3. package, Pythia data, production, examples, utils, BUILD_INFO.txt"
cp "$HERE"/src/xscape/*.py "$PKG/"
printf 'VERSION = "%s"\nLBT_TABLES_COMMIT = "%s"\n' "$XSCAPE_VERSION" "$LBT_TABLES_COMMIT" > "$PKG/_build.py"
PYTHIA=$(brew --prefix pythia)
pythia_lib=$(sed -n 's/.*"Pythia:versionNumber".*default="\([0-9.]*\)".*/\1/p' "$PYTHIA/share/Pythia8/xmldoc/Version.xml")
pythia_brew=$(brew list --versions pythia | awk '{print $2}')
case "$pythia_brew" in "$pythia_lib"*) ;; *)
  echo "Pythia xmldoc $pythia_lib does not match Homebrew pythia $pythia_brew" >&2; exit 1 ;; esac
mkdir -p "$TREE/Pythia8"
cp -R "$PYTHIA/share/Pythia8/xmldoc" "$PYTHIA/share/Pythia8/pdfdata" "$TREE/Pythia8/"
# glacier's production/ and examples/ (glacier-examples copies both, side by side) and its
# tools/ as utils/ (the xscape-* tool commands run these; glacier-utils copies them) without
# glacier's own (fetch, build, the gate): the tracked files only, so nothing local (a
# credentials file in remote_transfer/) comes along
mkdir -p "$TREE/production" "$TREE/examples" "$TREE/utils"
(cd "$GLACIER_ROOT/production" && git ls-files -z . | tar --null -T - -cf -) | tar -C "$TREE/production" -xf -
(cd "$GLACIER_ROOT/examples" && git ls-files -z . | tar --null -T - -cf -) | tar -C "$TREE/examples" -xf -
(cd "$GLACIER_ROOT/tools" && git ls-files -z . ':!glacier' ':!gate.py' ':!presets.toml' \
   ':!build_reference.sh' ':!check_docs.py' | tar --null -T - -cf -) | tar -C "$TREE/utils" -xf -
# glacier-selftest runs the image's check (packaging/container/image_check.py) where the wheels
# up to 1.9 had it, utils/container/
mkdir -p "$TREE/utils/container"
cp "$GLACIER_ROOT/packaging/container/image_check.py" "$TREE/utils/container/"
if grep -rlE '"private_key"|BEGIN [A-Z ]*PRIVATE KEY' "$TREE/production" "$TREE/examples" "$TREE/utils"; then
  echo "a file above holds a private key: not shipped" >&2; exit 1
fi
{
  echo "# xscape $XSCAPE_VERSION, built $(date -u +%Y-%m-%dT%H:%M:%SZ) on $(hostname -s)"
  echo "glacier $(git -C "$GLACIER_ROOT" rev-parse HEAD) $(git -C "$GLACIER_ROOT" status --porcelain --untracked-files=no | wc -l | tr -d ' ') modified"
  for d in . external_packages/music4gpu external_packages/iSS external_packages/3dMCGlauber \
           external_packages/freestream-milne external_packages/js-contrib; do
    echo "$d $(git -C "$XSCAPE_SRC/$d" rev-parse HEAD) $(git -C "$XSCAPE_SRC/$d" status --porcelain --untracked-files=no | wc -l | tr -d ' ') modified"
  done
  echo "LBT-tables $LBT_TABLES_COMMIT (not in the wheel: glacier-fetch-data lbt)"
  echo "macOS $(sw_vers -productVersion), $(xcodebuild -version | tr '\n' ' ')"
  echo "deployment target $MACOSX_DEPLOYMENT_TARGET, Python $("$PYTHON_BIN" -V 2>&1 | cut -d' ' -f2)"
  echo "Homebrew: $(brew list --versions gsl boost hdf5 pythia libomp | tr '\n' ' ')"
  echo "MUSIC music4gpu (Metal), USE_FREESTREAM=ON, USE_ROOT=OFF"
} > "$TREE/BUILD_INFO.txt"
cat "$TREE/BUILD_INFO.txt"
(cd "${LBT_TABLES_DIR:-$XSCAPE_SRC/external_packages/LBT-tables}" && find . -type f ! -name '.*' | sed 's|^\./||' | sort \
  | while read -r f; do printf '%s  %s\n' "$(shasum -a 256 "$f" | cut -d' ' -f1)" "$f"; done) \
  > "$PKG/lbt_tables.sha256"

say "4. wheel pack + delocate"
DI=$STAGE/glacier_macos-$XSCAPE_VERSION.dist-info
mkdir -p "$DI"
cat > "$DI/METADATA" <<EOF
Metadata-Version: 2.1
Name: glacier-macos
Version: $XSCAPE_VERSION
Summary: X-SCAPE with MUSIC on the Metal GPU, for Apple Silicon Macs
License: GPL-3.0-or-later
Requires-Python: ==$PYTHON_VERSION.*
Requires-Dist: pyglacier[analysis]==$PYGLACIER_VERSION
Requires-Dist: pelicanfs>=1.4
Requires-Dist: google-crc32c>=1.5
EOF
# (pelicanfs: fsspec's osdf:// and pelican:// for the notebooks and glacier-osdf, as in the
#  production image; google-crc32c: glacier-osdf's checksums)
cat > "$DI/WHEEL" <<EOF
Wheel-Version: 1.0
Generator: xscape-macos build_wheel.sh
Root-Is-Purelib: false
Tag: $PYTAG-$PYTAG-macosx_${MACOSX_DEPLOYMENT_TARGET/./_}_arm64
EOF
cat > "$DI/entry_points.txt" <<EOF
[console_scripts]
runJetscape = xscape.cli:run_jetscape
glacier-run = xscape.cli:run_in_workdir
glacier-fetch-data = xscape.cli:fetch_data
glacier-selftest = xscape.cli:selftest
glacier-osdf = xscape.cli:osdf
glacier-upload-follow = xscape.cli:upload_follow
glacier-jobmon = xscape.cli:jobmon
glacier-prodwizard = xscape.cli:prodwizard
glacier-h5-inspect = xscape.cli:h5_inspect
glacier-check-deposition = xscape.cli:check_deposition
glacier-gcs = xscape.cli:gcs
xscape-run = xscape.cli:old_command
xscape-fetch-data = xscape.cli:old_command
xscape-selftest = xscape.cli:old_command
xscape-osdf = xscape.cli:old_command
xscape-upload-follow = xscape.cli:old_command
xscape-jobmon = xscape.cli:old_command
xscape-prodwizard = xscape.cli:old_command
xscape-h5-inspect = xscape.cli:old_command
xscape-check-deposition = xscape.cli:old_command
xscape-gcs = xscape.cli:old_command
EOF
echo xscape > "$DI/top_level.txt"
rm -rf "$DIST"; mkdir -p "$DIST/raw"
"$WHEELPY" -m wheel pack "$STAGE" -d "$DIST/raw"
"$DELOCATE" --require-archs arm64 -w "$DIST" "$DIST"/raw/glacier_macos-*.whl
left=$("$LISTDEPS" --all "$DIST"/glacier_macos-*.whl | grep -E '^/(opt|usr/local)/' || true)
[ -z "$left" ] || { echo "libraries outside the wheel left: $left" >&2; exit 1; }

say "5. pyglacier wheel"
# from the tracked files only: no in-tree core, and setuptools' build/ and egg-info stay out
# of the checkout
rm -rf "$HERE/build/pyglacier_src"; mkdir -p "$HERE/build/pyglacier_src"
(cd "$PYG" && git ls-files -z . | tar --null -T - -cf -) | tar -C "$HERE/build/pyglacier_src" -xf -
# the copy sits inside this repository (setuptools-scm would read its state): fix the version
SETUPTOOLS_SCM_PRETEND_VERSION_FOR_PYGLACIER=$PYGLACIER_VERSION \
  "$UV" build --wheel --out-dir "$DIST" "$HERE/build/pyglacier_src" > "$HERE/build/pyglacier_build.log" 2>&1
unzip -Z1 "$DIST"/pyglacier-*.whl | grep "^pyglacier-$PYGLACIER_VERSION.dist-info/" > /dev/null \
  || { echo "the pyglacier wheel is not version $PYGLACIER_VERSION: $(ls "$DIST"/pyglacier-*.whl)" >&2; exit 1; }
# the jetscape shim comes with it; the type stub pyjetscape_core.pyi too, a compiled module not
unzip -Z1 "$DIST"/pyglacier-*.whl | grep -q '^jetscape/__init__.py$' \
  || { echo "the pyglacier wheel has no jetscape shim" >&2; exit 1; }
if unzip -Z1 "$DIST"/pyglacier-*.whl | grep -E '\.(so|dylib)$' > /dev/null; then
  echo "the pyglacier wheel contains a compiled core" >&2; exit 1
fi

say "6. lock"
# uv takes the target macOS from MACOSX_DEPLOYMENT_TARGET (default 13.0 for arm64)
echo "glacier-macos==$XSCAPE_VERSION" | MACOSX_DEPLOYMENT_TARGET=$MACOSX_DEPLOYMENT_TARGET "$UV" pip compile - --find-links "$DIST" --generate-hashes \
  --python-version "$PYTHON_VERSION" --python-platform aarch64-apple-darwin \
  -o "$DIST/glacier-$XSCAPE_VERSION-$PYTAG.lock.txt" -q
ls -la "$DIST"
