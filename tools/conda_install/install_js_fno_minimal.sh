#!/usr/bin/env bash
# Minimal install script for the js_fno conda environment.
# Only top-level/main packages are listed; conda/pip resolve dependencies.
# CUDA 12.x PyTorch builds are backward-compatible with the CUDA 13 driver.
#
# Usage: bash install_js_fno_minimal.sh [CUDA_VERSION] [CONDA_PREFIX]
#   CUDA_VERSION   the CUDA of PyTorch's wheels (cuXYZ), "none" for CPU/MPS (Mac Silicon),
#                  or omit to pick it from the NVIDIA driver (see _pick_cuda)
#   CONDA_PREFIX   directory to install Miniconda into if conda is not found (default: $HOME/miniconda3)
#   Examples:
#     bash install_js_fno_minimal.sh                        # CUDA from the driver
#     bash install_js_fno_minimal.sh 12.9                   # force CUDA 12.9
#     bash install_js_fno_minimal.sh none                   # CPU/MPS — use this on Mac Silicon
#     bash install_js_fno_minimal.sh none /opt/miniconda3   # CPU/MPS, custom conda prefix
#
# Environment variables:
#   JS_FNO_ENV_NAME=<name>   the environment's name (default js_fno)
#   JS_FNO_FORCE=1           replace an existing environment of that name (else: stop)
#   JS_FNO_NO_EDITABLE=1     skip the final `pip install -e` of pyglacier and glacier-contrib
#   JS_FNO_NO_MLX=1          skip MLX (installed on Apple Silicon, Darwin-arm64, only)
#   JS_FNO_NO_GLACIERFNO=1   skip glacierfno (glacier-ml-fno's inference, with its 4D neuraloperator)
#   JS_FNO_GLACIER_ML_FNO=<dir>  install glacierfno editable from that glacier-ml-fno checkout
#                            instead of from GitHub at GLACIER_ML_FNO_REF
set -euo pipefail

ENV_NAME="${JS_FNO_ENV_NAME:-js_fno}"      # JS_FNO_ENV_NAME=<name>: another name
PYTHON_VERSION="3.11"
CONDA_PREFIX="${2:-${HOME}/miniconda3}"

# glacier-ml-fno's glacierfno (the FNO's inference) and its 4D neuraloperator fork: the release
# that goes with this GLACIER (glacier-ml-fno's tag).  PyPI's neuraloperator does not build the 4D
# models, so the fork from the same tag replaces it.
GLACIER_ML_FNO_REPO="https://github.com/glacier-hic/glacier-ml-fno.git"
GLACIER_ML_FNO_REF="glacier-v0.5.0"

# ---------------------------------------------------------------------------
# The CUDA version of PyTorch's wheels: from the NVIDIA driver, not from an installed nvcc (an
# older system toolkit, such as Ubuntu's CUDA 12.4, would pick wheels of an old PyTorch).  The
# same choice as install_js_fno_build_minimal.sh, whose environment also builds MUSIC with it.
#   driver CUDA >= 13 -> 13.0 (cu130: GB10, GH200, Blackwell; driver R580 on)
#   driver CUDA 12.x  -> 12.9 (cu129: the newest CUDA 12 whose nvcc takes conda-forge's GCC 14,
#                        which ROOT 6.36 needs; any 12.x driver, e.g. R550 with CUDA 12.4,
#                        runs it through CUDA's minor-version compatibility, the code compiled
#                        for the GPU it was built on.  cu126 has a newer PyTorch, but its nvcc
#                        takes GCC <= 13 only, and with GCC 13 conda-forge has ROOT 6.34, too
#                        old for pyglacier's C++ RNTuple writers)
#   no NVIDIA driver  -> none (CPU; MPS on a Mac)
# ---------------------------------------------------------------------------
_driver_cuda() {
    command -v nvidia-smi &>/dev/null || return 0
    nvidia-smi 2>/dev/null | grep -o 'CUDA Version: *[0-9]*\.[0-9]*' | grep -o '[0-9]*\.[0-9]*' | head -1
}

_pick_cuda() {
    local drv major
    drv="$(_driver_cuda)"
    if [[ -z "${drv}" ]]; then
        echo "none"; return
    fi
    major="${drv%%.*}"
    if (( major >= 13 )); then
        echo "13.0"
    elif (( major == 12 )); then
        echo "12.9"
    else
        echo "WARNING: the driver runs CUDA ${drv} only; CUDA 12 needs driver R525 or newer." \
             "Installing without CUDA." >&2
        echo "none"
    fi
}

if [[ -z "${1:-}" ]]; then
    CUDA_VERSION="$(_pick_cuda)"
    if [[ "${CUDA_VERSION}" == "none" ]]; then
        echo "==> No NVIDIA driver with CUDA 12 or 13 found — using CPU/MPS mode"
    else
        echo "==> The driver runs CUDA $(_driver_cuda): installing CUDA ${CUDA_VERSION}"
    fi
else
    CUDA_VERSION="$1"
fi

# ---------------------------------------------------------------------------
# Ensure conda is available; offer to install Miniconda if it is not
# ---------------------------------------------------------------------------
# A conda that is installed but not on PATH (no `conda init` in the shell's rc file): load it
# from $CONDA_EXE or the usual install folders before offering a new Miniconda.
if ! command -v conda &>/dev/null; then
    for _base in "${CONDA_EXE:+$(dirname "$(dirname "${CONDA_EXE}")")}" "${HOME}/miniforge3" \
                 "${HOME}/miniconda3" "${HOME}/mambaforge" "${HOME}/anaconda3" "${CONDA_PREFIX}"; do
        if [[ -n "${_base}" && -f "${_base}/etc/profile.d/conda.sh" ]]; then
            echo "==> conda is not on PATH; using the one in ${_base}"
            # shellcheck source=/dev/null
            source "${_base}/etc/profile.d/conda.sh"
            break
        fi
    done
fi
if ! command -v conda &>/dev/null; then
    echo "conda not found."
    read -r -p "Install Miniconda to '${CONDA_PREFIX}'? [y/N] " _reply
    if [[ ! "${_reply}" =~ ^[Yy]$ ]]; then
        echo "Aborting — conda is required." >&2
        exit 1
    fi

    # Pick the right installer for the current OS / architecture
    _os="$(uname -s)"
    _arch="$(uname -m)"
    case "${_os}-${_arch}" in
        Linux-x86_64)   _installer="Miniconda3-latest-Linux-x86_64.sh" ;;
        Linux-aarch64)  _installer="Miniconda3-latest-Linux-aarch64.sh" ;;
        Darwin-x86_64)  _installer="Miniconda3-latest-MacOSX-x86_64.sh" ;;
        Darwin-arm64)   _installer="Miniconda3-latest-MacOSX-arm64.sh" ;;
        *)
            echo "Unsupported platform: ${_os}-${_arch}" >&2
            exit 1 ;;
    esac

    _url="https://repo.anaconda.com/miniconda/${_installer}"
    echo "==> Downloading ${_url}"
    curl -fsSL -o "/tmp/${_installer}" "${_url}"

    echo "==> Installing Miniconda to '${CONDA_PREFIX}'"
    bash "/tmp/${_installer}" -b -p "${CONDA_PREFIX}"
    rm "/tmp/${_installer}"

    # Initialise conda for this shell session without requiring a new login
    # shellcheck source=/dev/null
    source "${CONDA_PREFIX}/etc/profile.d/conda.sh"
    echo "==> Miniconda installed. To make conda available in future shells run:"
    echo "    ${CONDA_PREFIX}/bin/conda init $(basename "${SHELL}")"
else
    # Source conda.sh so 'conda activate' works inside the script if needed
    _conda_base="$(conda info --base 2>/dev/null)"
    # shellcheck source=/dev/null
    source "${_conda_base}/etc/profile.d/conda.sh"
fi

# Use mamba if available (faster solver), otherwise fall back to conda
SOLVER="conda"
command -v mamba &>/dev/null && SOLVER="mamba"

# ---------------------------------------------------------------------------
# Never replace an existing environment by accident (conda create -y would)
# ---------------------------------------------------------------------------
if conda env list | awk '{print $1}' | grep -qx "${ENV_NAME}"; then
    if [[ "${JS_FNO_FORCE:-0}" != "1" ]]; then
        echo "Environment '${ENV_NAME}' exists already. Remove it first" >&2
        echo "(conda env remove -n ${ENV_NAME}), set JS_FNO_FORCE=1 to replace it, or" >&2
        echo "choose another name with JS_FNO_ENV_NAME=<name>." >&2
        exit 1
    fi
    echo "==> JS_FNO_FORCE=1: replacing the existing environment '${ENV_NAME}'"
fi

# conda-forge only, in every conda call: an Anaconda/Miniconda base without a .condarc also lists
# `defaults`, and with it libmamba 1.5's solve for ROOT aborted on macOS ("Abort trap: 6"); it
# also kept defaults' python/openssl/zlib out.  A non-empty array, so bash 3.2 (macOS) takes it
# under `set -u`.
_CF=(-c conda-forge --override-channels)

# macOS: conda-forge's PyTorch, not PyPI's.  The PyPI wheels bring their own libomp.dylib, and
# pyglacier's core and the env's OpenBLAS load the env's (llvm-openmp): two OpenMP runtimes in
# one process abort (OMP: Error #15), whatever the import order.  conda-forge's PyTorch links the
# env's.  ROOT >= 6.36 (pyglacier's C++ RNTuple writers) is solved together with them, and in the
# build script with the compilers: ROOT 6.36 for osx-arm64 wants clang 18, and `compilers` alone
# takes the newest clang, after which ROOT could only be 6.34.
_IS_MAC=0; [[ "$(uname -s)" == "Darwin" ]] && _IS_MAC=1

echo "==> Creating environment '${ENV_NAME}' with Python ${PYTHON_VERSION}"
${SOLVER} create -n "${ENV_NAME}" python="${PYTHON_VERSION}" "${_CF[@]}" -y

# The new environment's own python, by full path: `conda run -n ENV pip` takes the first
# pip on PATH, which is another environment's when a venv is active
ENV_PY="$(conda env list | awk -v n="${ENV_NAME}" '$1 == n {print $NF}')/bin/python"
if [[ ! -x "${ENV_PY}" ]]; then
    echo "Can't find the python of the new environment '${ENV_NAME}' (${ENV_PY})" >&2
    exit 1
fi

echo "==> Installing ROOT (conda-forge) — do this before PyTorch to let the solver run first"
# ROOT >= 6.34 reads the RNTuple files of glacier-to-root.  < 6.38: ROOT 6.38 titles a
# truncated-float TTree leaf with the whole leaf list ('x[n]/f[0,0,12]'), which uproot
# can't parse (UnboundLocalError), so --format ttree --bits-p files become unreadable
# with uproot.  Lift the cap once uproot handles it.
if [[ "${_IS_MAC}" == "1" ]]; then
    ${SOLVER} install -n "${ENV_NAME}" "root>=6.36,<6.38" pytorch torchvision "${_CF[@]}" -y
else
    ${SOLVER} install -n "${ENV_NAME}" "root>=6.34,<6.38" "${_CF[@]}" -y
fi

if [[ "${_IS_MAC}" == "1" ]]; then
    echo "==> PyTorch from conda-forge (macOS: the env's OpenMP runtime; installed with ROOT)"
elif [[ "${CUDA_VERSION}" == "none" ]]; then
    echo "==> Installing PyTorch (CPU — no CUDA)"
    "${ENV_PY}" -m pip install torch torchvision
else
    # Convert "12.4" -> "cu124" for the PyTorch wheel index
    CUDA_TAG="cu$(echo "${CUDA_VERSION}" | tr -d '.')"
    echo "==> Installing PyTorch with CUDA ${CUDA_VERSION} support (${CUDA_TAG})"
    "${ENV_PY}" -m pip install torch torchvision \
        --index-url "https://download.pytorch.org/whl/${CUDA_TAG}"
fi

echo "==> Installing scientific / analysis packages (conda-forge)"
${SOLVER} install -n "${ENV_NAME}" \
    numpy matplotlib scipy h5py seaborn tqdm \
    jupyterlab notebook ipykernel metakernel \
    hdf5plugin pyyaml pandas ipywidgets \
    "pybind11>=3.0" pytest networkx vector fastjet \
    "${_CF[@]}" -y

# (No Accelerate BLAS on Apple Silicon any more: it was there to keep the PyPI torch wheel's
# libomp from meeting OpenBLAS's; conda-forge's PyTorch uses the env's.  With Accelerate,
# tests/pyglacier/test_resample.py's banded matmuls differed from the einsum reference by 1 ulp.)

echo "==> Installing pip-only packages"
# With their dependencies (none of them requires torch, so the CUDA build stays):
#   uproot/awkward: awkward-cpp, cramjam, xxhash, fsspec
#   pelicanfs: osdf:// reads (the trained runs, the productions); aiowebdav2 1.0 breaks
#   pelicanfs 1.5's listing
# neuraloperator: glacier-ml-fno's 4D fork, with glacierfno below (PyPI's has no 4D models)
#   pyvista (+ vtk), imageio, imageio-ffmpeg: contribs/Visualization
"${ENV_PY}" -m pip install \
    "pelicanfs>=1.4" "aiowebdav2<1" \
    "uproot>=5.7" \
    "awkward>=2" particle hist mplhep \
    "pyvista>=0.43" \
    "imageio>=2.9" \
    imageio-ffmpeg

# MLX (Apple's array framework, Metal) on Apple Silicon only; wheels need macOS >= 14,
# so a failed install warns instead of stopping the script.  It doesn't require torch.
if [[ "$(uname -s)-$(uname -m)" == "Darwin-arm64" && "${JS_FNO_NO_MLX:-0}" != "1" ]]; then
    echo "==> Installing MLX (Apple Silicon)"
    "${ENV_PY}" -m pip install "mlx>=0.30" \
        || echo "WARNING: MLX install failed (macOS >= 14 needed); the env works without it" >&2
fi

# ---------------------------------------------------------------------------
# The Python packages, editable, when the script runs from a glacier checkout: pyglacier
# (python/; pyjetscape_core is built later, with X-SCAPE; `import pyglacier` works before,
# with HAS_CORE False) and, once `tools/glacier fetch` has run, glacier-contrib (FastHydro,
# PyFNOHydro; an older js-contrib: FastHydro alone)
# ---------------------------------------------------------------------------
_GLACIER="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
_CONTRIB="${_GLACIER}/external/glacier-contrib"                  # GLACIER 1.3 on
[[ -d "${_CONTRIB}" ]] || _CONTRIB="${_GLACIER}/external/xscape/external_packages/js-contrib"   # up to 1.2
if [[ -f "${_GLACIER}/python/pyproject.toml" && "${JS_FNO_NO_EDITABLE:-0}" != "1" ]]; then
    echo "==> pip install -e pyglacier from ${_GLACIER}/python"
    "${ENV_PY}" -m pip install -e "${_GLACIER}/python"
    if [[ -f "${_CONTRIB}/pyproject.toml" ]]; then
        echo "==> pip install -e glacier-contrib from ${_CONTRIB}"
        "${ENV_PY}" -m pip install -e "${_CONTRIB}"
    elif [[ -f "${_CONTRIB}/contribs/FastHydro/pyproject.toml" ]]; then
        echo "==> pip install -e FastHydro from ${_CONTRIB}/contribs/FastHydro"
        "${ENV_PY}" -m pip install -e "${_CONTRIB}/contribs/FastHydro"
    fi
fi

# ---------------------------------------------------------------------------
# glacierfno (the FNO's inference: PyFnoHydro3d's live FNO) with glacier-ml-fno's 4D
# neuraloperator, after pyglacier, which glacierfno requires and which is not on PyPI.
# From GitHub at GLACIER_ML_FNO_REF, or editable from a checkout (JS_FNO_GLACIER_ML_FNO=<dir>).
# The trained runs are not installed: see the site's 3+1D FNO hydro page.
# ---------------------------------------------------------------------------
_FNO_EXTRAS="osdf"
[[ "$(uname -s)-$(uname -m)" == "Darwin-arm64" && "${JS_FNO_NO_MLX:-0}" != "1" ]] && _FNO_EXTRAS="osdf,mlx"
if [[ "${JS_FNO_NO_GLACIERFNO:-0}" == "1" ]]; then
    echo "==> JS_FNO_NO_GLACIERFNO=1: glacierfno not installed"
elif ! "${ENV_PY}" -c "import pyglacier" &>/dev/null; then
    echo "WARNING: glacierfno needs pyglacier (run the script from a glacier checkout, or" >&2
    echo "         pip install -e <glacier>/python first); glacierfno not installed" >&2
elif [[ -n "${JS_FNO_GLACIER_ML_FNO:-}" ]]; then
    echo "==> pip install -e glacierfno and its 4D neuraloperator from ${JS_FNO_GLACIER_ML_FNO}"
    "${ENV_PY}" -m pip install -e "${JS_FNO_GLACIER_ML_FNO}/python[${_FNO_EXTRAS}]" \
        -e "${JS_FNO_GLACIER_ML_FNO}/external/neuraloperator-4d-2.0.0"
else
    echo "==> Installing glacierfno and its 4D neuraloperator (glacier-ml-fno ${GLACIER_ML_FNO_REF})"
    "${ENV_PY}" -m pip install \
        "glacierfno[${_FNO_EXTRAS}] @ git+${GLACIER_ML_FNO_REPO}@${GLACIER_ML_FNO_REF}#subdirectory=python" \
        "neuraloperator @ git+${GLACIER_ML_FNO_REPO}@${GLACIER_ML_FNO_REF}#subdirectory=external/neuraloperator-4d-2.0.0"
fi

_CONDA_SH="$(conda info --base)/etc/profile.d/conda.sh"
echo ""
echo "Done. Activate with:  conda activate ${ENV_NAME}"
echo "  In a shell without \`conda init\` (\"conda: command not found\"), load conda first:"
echo "    source ${_CONDA_SH} && conda activate ${ENV_NAME}"
echo "  or keep that line as an alias in your shell's rc file, e.g."
echo "    alias ${ENV_NAME//[^A-Za-z0-9]/-}-env='source ${_CONDA_SH} && conda activate ${ENV_NAME}'"
echo "Register Jupyter kernel:  ${ENV_PY} -m ipykernel install --user --name ${ENV_NAME}"
