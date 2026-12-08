#!/usr/bin/env bash
# tools/build_reference.sh DEST [PRESET]
#
# Build the reference the way js-contrib users build it, without the manifest:
# X-SCAPE at contrib a5992989, the components from its get_*.sh scripts, js-contrib at the tag
# v1.9 (JS_CONTRIB_REF=glacier-transition: the step-3/4 reference) and the LBT tables from
# get_lbtTab.sh; then the same preset as
# `tools/glacier build`, so only the way the sources were fetched differs.
# Run it in the build environment (on the GB10: conda activate js_fno).
set -euo pipefail

DEST=${1:?usage: build_reference.sh DEST [PRESET]}
PRESET=${2:-cuda}
XSCAPE_REPO=https://github.com/JETSCAPE/X-SCAPE.git
XSCAPE_COMMIT=a5992989f3e16abc5f603dfb2cb239fb3cf353b3
JS_CONTRIB_REF=${JS_CONTRIB_REF:-v1.9}
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ ! -d "$DEST/.git" ]; then
  git clone --quiet "$XSCAPE_REPO" "$DEST"
fi
git -C "$DEST" checkout --quiet --detach "$XSCAPE_COMMIT"

cd "$DEST/external_packages"
[ -d music4gpu ]        || bash get_music4gpu.sh
[ -d iSS ]              || bash get_iSS.sh
[ -d 3dMCGlauber ]      || bash get_3dglauber.sh
[ -d freestream-milne ] || bash get_freestream-milne.sh
[ -d js-contrib ]       || bash get_js_contrib.sh
git -C js-contrib checkout --quiet --detach "$JS_CONTRIB_REF"
[ -d LBT-tables ]       || bash get_lbtTab.sh

for d in music4gpu iSS 3dMCGlauber freestream-milne js-contrib LBT-tables-repo; do
  printf '%-18s %s\n' "$d" "$(git -C "$d" rev-parse HEAD)"
done

python3 "$HERE/glacier" build --preset "$PRESET" --xscape "$DEST"
