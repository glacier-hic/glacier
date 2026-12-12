#!/bin/bash
# tools/slurm_hadronize.sh -- stage 2 (CPU) on a SLURM cluster: run_hadronize.py on the
# particlize files of a stage-1 campaign, in the same container, without a GPU.  The full
# guide is README_SLURM.md next to this script (tools/README_SLURM.md).
#
# One array task = one directory of the campaign: task t hadronizes $WORK/$CAMPAIGN/t<ttt>/,
# the OUTDIR of stage-1 task t (slurm_prod_array.sh), P files at once.  So the --array of
# stage 1 covers the campaign; a task whose directory doesn't exist does nothing.
# INPUTS="..." (directories, particlize files or quoted globs, as paths inside the container,
# /work/...) hadronizes those instead.  slurm_prod_array.sh HADRONIZE=1 submits this script
# itself, each task starting when its stage-1 task has finished.
#
#   CAMPAIGN=c2 sbatch --array=0-19 tools/slurm_hadronize.sh
#   CAMPAIGN=c2 HAD_ARGS="--oversample 400 --oversample-bg per-pthat-bin --n-frag 50 \
#     --keep-bits-p 12 --keep-bits-x 8" sbatch --array=0-19 tools/slurm_hadronize.sh
#   CAMPAIGN=OO_c1 sbatch --array=0-9 tools/slurm_hadronize.sh       # O+O: the bulk
#   CAMPAIGN=c2 INPUTS="/work/c2/t*/*_particlize.h5" sbatch --array=0 tools/slurm_hadronize.sh
#   CAMPAIGN=c2 DRY_RUN=1 bash tools/slurm_hadronize.sh               # print, run nothing
#
# The campaign's driver comes from its campaign.env (written by slurm_prod_array.sh): isr
# hadronizes the O+O bulk (--tags bulk_bg), jet-wake all three tags.  For a campaign without
# that file, DRIVER=isr (or PROD=oo) says so.  A --hadronize-xml of stage 1 (HADRONIZE_XML=)
# is passed on, unless HAD_ARGS has its own.
#
# hadronize.py uses one core per process: P = cpus-per-task processes, OMP_NUM_THREADS=1.
# Memory ~1.6 GB per process (~1.7 GB with 2000-sample backgrounds): --mem ~2 GB x P.
# Time: Au+Au, both legs at 500 oversamples, ~10.6 s per event and process (8.8 s with
# --correlated); one process does ~340 events/h, so ~6-7 processes keep up with a stage 1 of
# 2,000 events/h.  Resubmit the same command to finish an interrupted pass.
#
# Choose HAD_ARGS once per campaign and keep them for every task and resubmission: complete
# files are skipped whatever settings made them.
#
#SBATCH --job-name=xscape_had
#SBATCH --cpus-per-task=16
#SBATCH --mem=32G
#SBATCH --time=12:00:00
#SBATCH --array=0-9
#SBATCH --output=xscape_had_%A_%a.out

set -u
die()  { echo "slurm_hadronize.sh: $*" >&2; exit 1; }
warn() { echo "slurm_hadronize.sh: warning: $*" >&2; }

# ── Arguments: --dry-run, --check, NAME=VALUE settings ──────────────────────────────────
SETTINGS="SIF WORK MODULES DRIVER PROD CAMPAIGN THREADS P INPUTS HAD_ARGS BINDS DRY_RUN EXAMPLE"
while [ $# -gt 0 ]; do
  case $1 in
    --dry-run) DRY_RUN=1 ;;
    --check)   DRY_RUN=2 ;;
    [A-Z]*=*)  name=${1%%=*}
               case " $SETTINGS " in
                 *" $name "*) printf -v "$name" '%s' "${1#*=}"; export "${name?}" ;;
                 *) die "unknown setting '$name' (one of: $SETTINGS)" ;;
               esac ;;
    *)         die "unknown argument '$1' (settings are NAME=VALUE; options of hadronize.py go in HAD_ARGS)" ;;
  esac
  shift
done

# ── Settings (environment variables or NAME=VALUE arguments override them) ───────────
if [ -z "${SIF:-}" ]; then                  # the stage-1 image; no GPU needed
  SIF=$HOME/glacier_prod.sif; [ -f "$SIF" ] || [ ! -f "$HOME/xscape_prod.sif" ] || SIF=$HOME/xscape_prod.sif
fi
[ -n "${WORK:-}" ] || [ -n "${SCRATCH:-}" ] ||
  warn "WORK is $HOME/xscape_prod (no \$SCRATCH here): campaigns write TBs, set WORK to your scratch space"
WORK=${WORK:-${SCRATCH:-$HOME}/xscape_prod} # bound to /work, as in slurm_prod_array.sh
MODULES=${MODULES:-}                        # modules to load first, e.g. "apptainer"
DRIVER=${DRIVER:-}                          # the stage-1 driver: jet-wake | isr (default: the
                                            # campaign's campaign.env, else jet-wake)
PROD=${PROD:-}                              # the old name: auau = jet-wake, oo = isr
CAMPAIGN=${CAMPAIGN:-}                      # default: AuAu_0_10_jet / OO_isr, as in stage 1
THREADS=${THREADS:-1}                       # OMP_NUM_THREADS per hadronize.py process
P=${P:-}                                    # processes at once (default cpus-per-task / THREADS)
INPUTS=${INPUTS:-}                          # instead of the task's directory
# Options for hadronize.py (via run_hadronize.py); defaults per driver below.  For pT-hat-window
# campaigns analysed per window add --oversample-bg per-pthat-bin; for jet - background with
# fewer oversamples, --correlated (not together with --oversample-bg).
HAD_ARGS=${HAD_ARGS:-}
BINDS=${BINDS:-}                            # more binds, e.g. "$HOME/xml:/xml" (--hadronize-xml)
DRY_RUN=${DRY_RUN:-0}                       # 1 (--dry-run): print, run nothing; 2 (--check): + the
                                            # image's run_hadronize.py --dry-run (the plan)

# the image's drivers: GLACIER's production/; js-contrib's images (up to v1.9):
# EXAMPLE=/opt/X-SCAPE/external_packages/js-contrib/contribs/PyJetscape/example
EXAMPLE=${EXAMPLE:-/opt/glacier/production}

# Modules first (apptainer is a module on most clusters): MODULES="apptainer" loads it in the
# job's own shell, which a batch script may have to set up itself (Lmod or Environment Modules).
load_modules() {
  [ -n "$MODULES" ] || return 0
  set +u                                    # the module systems' scripts use unset variables
  if ! type module > /dev/null 2>&1; then
    for f in ${LMOD_PKG:+"$LMOD_PKG/init/bash"} ${MODULESHOME:+"$MODULESHOME/init/bash"} \
             /etc/profile.d/lmod.sh /etc/profile.d/modules.sh /usr/share/lmod/lmod/init/bash \
             /usr/share/Modules/init/bash; do
      [ -f "$f" ] && { . "$f"; break; }
    done
  fi
  type module > /dev/null 2>&1 || { set -u; die "MODULES=$MODULES: no module command here (load" \
    "them before sbatch and leave MODULES empty, or ask the site how a batch job loads modules)"; }
  # shellcheck disable=SC2086  # MODULES: one or more module names
  local log; log=$(mktemp) || die mktemp
  if ! module load $MODULES > "$log" 2>&1; then  # in this shell: a subshell would load nothing
    set -u; cat "$log" >&2; rm -f "$log"
    die "module load $MODULES failed (module spider apptainer: the site's name may differ," \
        "e.g. tacc-apptainer, singularity)"
  fi
  rm -f "$log"
  set -u
}

# ── Checks ───────────────────────────────────────────────────────────────────────────
case $DRY_RUN in 0|1|2) ;; *) die "DRY_RUN must be 0, 1 or 2, got '$DRY_RUN'" ;; esac
case $PROD in
  '')   ;;
  auau) [ -z "$DRIVER" ] || [ "$DRIVER" = jet-wake ] || die "PROD=auau is DRIVER=jet-wake; set only DRIVER" ; DRIVER=jet-wake ;;
  oo)   [ -z "$DRIVER" ] || [ "$DRIVER" = isr ] || die "PROD=oo is DRIVER=isr; set only DRIVER" ; DRIVER=isr ;;
  *)    die "PROD must be auau or oo (the old names of DRIVER=jet-wake / isr), got '$PROD'" ;;
esac
# the campaign's name before its manifest: the given one, else the default of the given driver
[ -n "$CAMPAIGN" ] || case $DRIVER in isr) CAMPAIGN=OO_isr ;; *) CAMPAIGN=AuAu_0_10_jet ;; esac
case $CAMPAIGN in .*|-*|*[!A-Za-z0-9._-]*|'') die "CAMPAIGN '$CAMPAIGN': use letters, digits, '.', '_', '-'" ;; esac

# The campaign's settings from stage 1 (slurm_prod_array.sh, 1.2.0 on): its driver, the binds
# of its own input files and its --hadronize-xml.
MF=$WORK/$CAMPAIGN/campaign.env
mf() { local v; v=$(sed -n "s/^$1=//p" "$MF" | head -1); [ -n "$v" ] && eval "printf '%s' $v"; }
in_binds= had_xml=
if [ -f "$MF" ]; then
  mdriver=$(mf DRIVER)
  [ -z "$DRIVER" ] || [ "$DRIVER" = "$mdriver" ] ||
    die "DRIVER=$DRIVER, but the campaign ran $mdriver ($MF)"
  DRIVER=$mdriver
  in_binds=$(mf INFO_IN_BINDS)
  had_xml=$(mf INFO_HADRONIZE_XML)
fi
DRIVER=${DRIVER:-jet-wake}
case $DRIVER in
  jet-wake) : "${HAD_ARGS:=--oversample 400 --n-frag 50 --keep-bits-p 12 --keep-bits-x 8}" ;;
  isr)      : "${HAD_ARGS:=--oversample 100}"
            # the jet hadrons of O+O are made in the job (iColored); hadronize.py makes the bulk
            case " $HAD_ARGS " in *" --tags"*) ;; *) HAD_ARGS="--tags bulk_bg $HAD_ARGS" ;; esac ;;
  *)        die "DRIVER=$DRIVER hadronizes in the job: nothing for stage 2 (jet-wake and isr have one)" ;;
esac
if [ -n "$had_xml" ]; then
  case " $HAD_ARGS " in *" --hadronize-xml"*) ;; *) HAD_ARGS="$HAD_ARGS --hadronize-xml $had_xml" ;; esac
fi
TASK=${SLURM_ARRAY_TASK_ID:-0}
CPUS=${SLURM_CPUS_PER_TASK:-$(nproc)}
load_modules
CT=$(command -v apptainer || command -v singularity) ||
  { [ "$DRY_RUN" = 1 ] && CT=apptainer; } ||
  die "neither apptainer nor singularity found: load its module first (ml apptainer before sbatch," \
      "or MODULES=apptainer)"
[ -f "$SIF" ] || [ "$DRY_RUN" = 1 ] || die "SIF=$SIF not found"
case $THREADS in ''|*[!0-9]*|0) die "THREADS must be a positive integer" ;; esac
: "${P:=$(( CPUS / THREADS ))}"
case $P in ''|*[!0-9]*|0) die "P must be a positive integer, got '$P'" ;; esac
# run_hadronize.py: production/common/ (GLACIER 1.1.0 on), before it the jet production's folder
HAD_DIR=$EXAMPLE/common
if [ "$DRY_RUN" != 1 ] && ! "$CT" exec "$SIF" test -f "$HAD_DIR/run_hadronize.py"; then
  HAD_DIR=$EXAMPLE/prod_AuAu_0_10_jet
fi

if [ -n "$INPUTS" ]; then
  inputs=$INPUTS
  where=$INPUTS
else
  TAG=$(printf "t%03d" "$TASK")
  if [ ! -d "$WORK/$CAMPAIGN/$TAG" ] && [ "$DRY_RUN" = 0 ]; then
    echo "slurm_hadronize.sh: task $TASK: no $WORK/$CAMPAIGN/$TAG, nothing to do"
    exit 0
  fi
  inputs=/work/$CAMPAIGN/$TAG
  where=$WORK/$CAMPAIGN/$TAG
fi
binds="$WORK:/work${in_binds:+,$in_binds}${BINDS:+,$BINDS}"

# ── Run ──────────────────────────────────────────────────────────────────────────────
echo "[$(date +%F\ %T)] task $TASK on $(hostname): $DRIVER campaign $CAMPAIGN, $P processes x" \
     "$THREADS thread(s), inputs $where"
echo "  hadronize options: $HAD_ARGS"
[ -n "$MODULES" ] && echo "  modules: $MODULES ($CT)"

set -f   # a glob in INPUTS is for run_hadronize.py inside the container, not for this shell
# shellcheck disable=SC2206  # inputs (globs expanded by run_hadronize.py) and HAD_ARGS
cmd=("$CT" exec --env "OMP_NUM_THREADS=$THREADS,OMP_WAIT_POLICY=passive,OPENBLAS_NUM_THREADS=1"
  --pwd "$HAD_DIR" --bind "$binds" "$SIF" ./run_hadronize.py $inputs -j "$P" $HAD_ARGS)
if [ "$DRY_RUN" != 0 ]; then
  echo "dry run: nothing is started; task $TASK would run"
  printf '%q ' "${cmd[@]}"; echo
  if [ "$DRY_RUN" = 2 ]; then
    [ -d "$WORK" ] || die "--check: $WORK does not exist"
    echo "run_hadronize.py's plan in the image:"
    "${cmd[@]}" --dry-run 2>&1 | sed 's/^/  /'
  fi
  exit 0
fi
"${cmd[@]}"
rc=$?
echo "[$(date +%F\ %T)] task $TASK: run_hadronize.py exited with $rc"
exit $rc
