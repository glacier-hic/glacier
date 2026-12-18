# fno_requirements.sh -- sourced by build_wheel.sh, build_pyglacier.sh and release.sh: the FNO
# packages of the Mac wheel's lock (GLACIER 1.3 on, decided 2026-12-18: MLX and the FNO install
# by default, PyTorch stays an optional extra outside the lock).
#
#   fno_requirements      # prints the requirement lines for `uv pip compile -`
#
# glacierfno (glacier-ml-fno, with neuralop_mlx) and glacier-contrib (pyfnohydro3d) are pure-
# Python wheels from their GitHub releases, named by URL as glacier-macos is; mlx is pinned
# exactly (its versions differ by ~3e-7 in the FNO's output). The versions are versions.env's.
# FNO_WHEELS=<dir>: take the two wheels from <dir> instead (a test build before their releases).
# FNO=0: no FNO packages (the lock of 1.2.0 and earlier).
fno_requirements() {
  [ "${FNO:-1}" = 0 ] && return 0
  : "${GLACIERFNO_VERSION:?versions.env: GLACIERFNO_VERSION}" "${GLACIER_CONTRIB_VERSION:?versions.env: GLACIER_CONTRIB_VERSION}" \
    "${MLX_VERSION:?versions.env: MLX_VERSION}"
  local fwhl="glacierfno-$GLACIERFNO_VERSION-py3-none-any.whl"
  local cwhl="glacier_contrib-$GLACIER_CONTRIB_VERSION-py3-none-any.whl"
  if [ -n "${FNO_WHEELS:-}" ]; then
    local d; d=$(cd "$FNO_WHEELS" && pwd)
    echo "glacierfno @ file://$d/$fwhl"
    echo "glacier-contrib @ file://$d/$cwhl"
  else
    echo "glacierfno @ https://github.com/glacier-hic/glacier-ml-fno/releases/download/glacier-v$GLACIERFNO_VERSION/$fwhl"
    echo "glacier-contrib @ https://github.com/glacier-hic/glacier-contrib/releases/download/glacier-v$GLACIER_CONTRIB_VERSION/$cwhl"
  fi
  echo "mlx==$MLX_VERSION"
}
