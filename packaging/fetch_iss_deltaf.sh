#!/bin/bash
# fetch_iss_deltaf.sh ISS_DIR -- iSS's NEoS4D delta-f tables, when its own download failed.
#
# iSS's iSS_tables/deltaf_tables/urqmd/download_NEoS4D_deltafCoeffs.sh asks Dropbox with dl=0,
# which now returns Dropbox's preview page (HTML), not the archive, and its two tables go
# missing (2026-11-02).  This fetches them with dl=1 when their checksums (those of the Mac
# wheel 0.1.0) do not match, and checks them.  Used by packaging/macos/release.sh and the
# image (packaging/container/Dockerfile.prod).
set -euo pipefail
DELTAF=${1:?ISS_DIR}/iSS_tables/deltaf_tables/urqmd
DELTAF_URL='https://www.dropbox.com/scl/fi/3n8v1sgwuin72oh61uruz/NEoS4D_deltafCoeffs.tar.gz?rlkey=gvh94axcrszee2hb42woru82t&dl=1'
DELTAF_SHA="cf08dc0da513762d0a74b150d60ff2d6bee720189f8bfe62af4b91252cb8294b  NEoS4D_22mom_deltafCoeff.bin
33a562ac8f0cee2e027a37f2f0ca069499e870b2b6906e07e760644d2ebfd1e4  NEoS4D_CE_deltafCoeff.bin"
# GNU sha256sum (Linux, the image); else shasum (macOS 26 has a BSD sha256sum without --status or a check list on stdin)
sha() { if sha256sum --version 2>/dev/null | grep -q GNU; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
if (cd "$DELTAF" && echo "$DELTAF_SHA" | sha -c --status 2>/dev/null); then
  echo "iSS's NEoS4D delta-f tables: ok"
  exit 0
fi
echo "iSS's NEoS4D delta-f tables: fetched again (Dropbox, dl=1)"
curl -fsSL "$DELTAF_URL" | tar -xzf - -C "$DELTAF"
(cd "$DELTAF" && echo "$DELTAF_SHA" | sha -c) \
  || { echo "iSS's NEoS4D delta-f tables: checksums differ" >&2; exit 1; }
