#!/bin/bash
# tools/slurm_prod_array.sh -- stage 1 (GPU) campaigns on a SLURM cluster, in the production
# container (Apptainer/Singularity), with any production driver.  The full guide is
# README_SLURM.md next to this script (tools/README_SLURM.md): copy the two scripts
# (this one and slurm_hadronize.sh) and the README, and nothing else from the checkout is needed.
#
# One array task = one GPU, filled with P production jobs at once (run_jobs.sh -j P).  A job
# keeps ~1 core busy on average and the GPU only a little, so a GPU needs ~10 jobs, and the
# cores per GPU set the rate.  Separate SLURM jobs can't share a GPU unless the site offers
# --gres=shard/mps.
#
#   sbatch tools/slurm_prod_array.sh                                # jet-wake, Au+Au, 10 GPUs
#   CAMPAIGN=c2 sbatch --array=0-19 tools/slurm_prod_array.sh -- \
#     --pthat-bins 10-20,20-30,30-40 --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both
#   PRESET=auau_jet CAMPAIGN=c2 sbatch --array=0-19 tools/slurm_prod_array.sh    # the same
#   DRIVER=jet XML=PbPb_0_10_jet.xml GRID=grid_PbPb.yaml CAMPAIGN=pbpb_single EVENTS=40 \
#     sbatch tools/slurm_prod_array.sh -- --reuse 10                # one hydro leg, 10 jets each
#   DRIVER=vacuum XML=pp19_200.xml CAMPAIGN=pp200 EVENTS=500 \
#     sbatch --gres=none --cpus-per-task=32 tools/slurm_prod_array.sh   # p+p reference, no GPU
#   DRIVER=isr CAMPAIGN=OO_c1 sbatch --mem=40G tools/slurm_prod_array.sh -- \
#     --bulk-hadrons 10 --no-particlize --no-hydro-file              # O+O, hadron files only
#   DRY_RUN=1 bash tools/slurm_prod_array.sh                        # print, run nothing
#   bash tools/slurm_prod_array.sh --check                          # + the image's own checks
#
# Settings are environment variables, or NAME=VALUE arguments before '--' (sbatch passes the
# arguments after the script's name on):  sbatch tools/slurm_prod_array.sh DRIVER=jet EVENTS=40
# -- --reuse 10.  Everything after '--' goes to every job's driver.  Resubmit the same command
# to resume: each task skips its finished jobs.
#
# Drivers (DRIVER=; run_jobs.sh --driver, GLACIER 1.1.0 and later images):
#   jet-wake     run_prod_jet.py: the jet and its wake, two hydro legs (default; PROD=auau)
#   jet          run_prod_jet_single.py: one hydro leg, recoils and holes, no wake (--reuse N)
#   jet-wake-2d  run_prod_wake_2d.py: the wake in 2+1D hydro with an eta response
#   vacuum       run_prod_vacuum.py: the p+p reference, no hydro, no GPU
#   hydro        run_prod.py: the 3+1D medium alone (FNO training data)
#   isr          run_prod_oo_isr.py: O+O / p+p with ISR (PROD=oo)
#
# Output, per task t = SLURM_ARRAY_TASK_ID:
#   $WORK/$CAMPAIGN/t<ttt>/          the task's run_jobs.sh OUTDIR (campaign <CAMPAIGN>_t<ttt>)
#   $WORK/$CAMPAIGN/campaign.env     the campaign's settings (written by the first task; a
#                                    resubmission with other settings is refused, MANIFEST=)
#   $WORK/$CAMPAIGN/seeds_used.tsv   the seed registry, shared by all tasks
#   $WORK/lbt_cache/                 LBT's shared table cache (the jet drivers)
#
#SBATCH --job-name=xscape_prod
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=20
#SBATCH --mem=96G
#SBATCH --time=24:00:00
#SBATCH --array=0-9
#SBATCH --output=xscape_prod_%A_%a.out

set -u
die()  { echo "slurm_prod_array.sh: $*" >&2; exit 1; }
warn() { echo "slurm_prod_array.sh: warning: $*" >&2; }

# ── Arguments: --dry-run, --check, NAME=VALUE settings, then -- and the driver's options ──
SETTINGS="SIF WORK MODULES NODE_TMP UNPACK DRIVER PROD PRESET PRESETS XML GRID HADRONIZE_XML XML_SET CAMPAIGN TAG_PREFIX
  P OMP_THREADS NJOBS EVENTS SEED_MODE SEED_BASE MUSIC_CUDA_SYNC LBT_CACHE STAGGER USE_MPS CHECK_DEPOSITION
  MANIFEST HADRONIZE HAD_SCRIPT HAD_SBATCH HAD_ARGS BINDS DRY_RUN EXTRA_ARGS EXAMPLE"
DARGS=()                                    # the driver options after --
while [ $# -gt 0 ]; do
  case $1 in
    --dry-run) DRY_RUN=1 ;;
    --check)   DRY_RUN=2 ;;
    --)        shift; DARGS=("$@"); break ;;
    [A-Z]*=*)  name=${1%%=*}
               case " $(echo $SETTINGS) " in
                 *" $name "*) printf -v "$name" '%s' "${1#*=}"; export "${name?}" ;;
                 *) die "unknown setting '$name' (one of: $(echo $SETTINGS))" ;;
               esac ;;
    *)         die "unknown argument '$1': settings are NAME=VALUE, the driver's options go after --" ;;
  esac
  shift
done

# ── Settings (environment variables or NAME=VALUE arguments override them) ───────────
if [ -z "${SIF:-}" ]; then                  # the image: apptainer pull glacier_prod.sif docker://ghcr.io/glacier-hic/glacier-prod:cu124
  SIF=$HOME/glacier_prod.sif; [ -f "$SIF" ] || [ ! -f "$HOME/xscape_prod.sif" ] || SIF=$HOME/xscape_prod.sif
fi
[ -n "${WORK:-}" ] || [ -n "${SCRATCH:-}" ] ||
  warn "WORK is $HOME/xscape_prod (no \$SCRATCH here): campaigns write TBs, set WORK to your scratch space"
WORK=${WORK:-${SCRATCH:-$HOME}/xscape_prod} # bound to /work; writable, shared by the tasks: the
                                            # output (set it to the site's scratch space)
MODULES=${MODULES:-}                        # modules to load first, e.g. "apptainer" (the site's
                                            # name: tacc-apptainer, singularity, ...)
NODE_TMP=${NODE_TMP:-}                      # node-local folder for Apptainer's temporary files
                                            # (default $SLURM_TMPDIR, $TMPDIR of the job, /tmp)
UNPACK=${UNPACK:-auto}                      # 1: unpack the image once per task to NODE_TMP and run
                                            # from there; auto: only where the site's Apptainer
                                            # converts the SIF on every exec; 0: never
DRIVER=${DRIVER:-}                          # jet-wake (default) | jet | jet-wake-2d | vacuum | hydro | isr
PROD=${PROD:-}                              # the old name: auau = jet-wake, oo = isr
PRESET=${PRESET:-}                          # a production of tools/prod_presets.json (auau_jet,
                                            # auau_particlize_only, auau_hadrons_only, oo_hadrons,
                                            # oo_full, pbpb_zjet): driver, options, EVENTS, ...
PRESETS=${PRESETS:-}                        # that file (default: next to this script, else the image's)
XML=${XML:-}                                # the user XML (--user-xml): a name in the image's
                                            # production/config/ (PbPb_0_10_jet.xml), or a file
                                            # on this machine (bound read-only), or a container path
GRID=${GRID:-}                              # the output grid (--grid): grid_PbPb.yaml, ... (as XML)
HADRONIZE_XML=${HADRONIZE_XML:-}            # --hadronize-xml (as XML)
XML_SET=${XML_SET:-}                        # --xml-set PATH=VALUE edits of the user XML, separated
                                            # by spaces or ';': "Eloss/Matter/Q0=1.5;Eloss/Lbt/alphas=0.28"
CAMPAIGN=${CAMPAIGN:-}                      # letters, digits, . _ - (default: per driver, below)
TAG_PREFIX=${TAG_PREFIX:-}                  # file names <prefix without _seed>_<campaign>_...
                                            # (default: from the job XML's system, e.g.
                                            # PbPb_0_10_jet_seed); letters, digits, . _ -, ending in _seed
P=${P:-}                                    # production jobs at once per GPU (default 10; vacuum:
                                            # one per CPU)
OMP_THREADS=${OMP_THREADS:-}                # OMP_NUM_THREADS per job (default: the task's CPUs
                                            # shared equally, cpus-per-task / P); more than that
                                            # oversubscribes the cores, as measured best on the
                                            # 3090 box (10 jobs x 3 threads on 24 hardware threads)
NJOBS=${NJOBS:-40}                          # jobs (= output files) per array task
EVENTS=${EVENTS:-}                          # events per job (default per driver, below)
SEED_MODE=${SEED_MODE:-registry}            # registry | ranges
SEED_BASE=${SEED_BASE:-1}                   # ranges: the first seed of task 0
MUSIC_CUDA_SYNC=${MUSIC_CUDA_SYNC:-block}   # block: the host sleeps while it waits for the
                                            # GPU, ~30 % less CPU per event (auto: CUDA's default)
LBT_CACHE=${LBT_CACHE:-}                    # LBT's tables shared read-only by all jobs of a node
                                            # (-0.6 GB and 6-11 s per job); a path inside the
                                            # container, default /work/lbt_cache/lbt_tables_v1.bin
                                            # for the jet drivers (and isr --eloss matter+lbt); none: off
STAGGER=${STAGGER:-}                        # s between the first P jobs' starts (memory peaks
                                            # apart); default 12 for jet-wake and jet, else 0
USE_MPS=${USE_MPS:-0}                       # 1: run_jobs.sh --mps (+5-12 % where it works;
                                            # never tried on a cluster: test it first)
CHECK_DEPOSITION=${CHECK_DEPOSITION:-}      # jet-wake: after the jobs, flag jobs whose droplets
                                            # per event are below half the task's median (default 1)
MANIFEST=${MANIFEST:-check}                 # check: refuse a resubmission whose settings differ
                                            # from campaign.env; warn: only say so; off
HADRONIZE=${HADRONIZE:-0}                   # 1: the first task submits stage 2 (slurm_hadronize.sh)
                                            # for the same tasks, each starting when its stage-1
                                            # task has finished (--dependency=aftercorr)
HAD_SCRIPT=${HAD_SCRIPT:-}                  # slurm_hadronize.sh (default: next to this script in
                                            # the folder sbatch was run from, or its tools/)
HAD_SBATCH=${HAD_SBATCH:-}                  # stage 2's sbatch options, e.g. "-p cpu -A abc --mem=48G"
HAD_ARGS=${HAD_ARGS:-}                      # stage 2's hadronize.py options (slurm_hadronize.sh)
BINDS=${BINDS:-}                            # more binds, e.g. "$HOME/xml:/xml"
DRY_RUN=${DRY_RUN:-0}                       # 1 (--dry-run): print, run nothing, no image needed;
                                            # 2 (--check): also ask the image (driver, files, jobs)
EXTRA_ARGS=${EXTRA_ARGS:-}                  # driver options as one string (before 1.2.0; the
                                            # options after -- are the same, without quoting trouble)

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
TASK=${SLURM_ARRAY_TASK_ID:-0}
CPUS=${SLURM_CPUS_PER_TASK:-$(nproc)}
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)   # under sbatch: SLURM's copy of the script
load_modules
CT=$(command -v apptainer || command -v singularity) ||
  { [ "$DRY_RUN" = 1 ] && CT=apptainer; } ||
  die "neither apptainer nor singularity found: load its module first (ml apptainer before sbatch," \
      "or MODULES=apptainer)"
[ -f "$SIF" ] || [ "$DRY_RUN" = 1 ] ||
  die "SIF=$SIF not found (apptainer pull glacier_prod.sif docker://ghcr.io/glacier-hic/glacier-prod:cu124)"

# ── Apptainer on the node: its temporary folder on the node's own disk, and the image unpacked
# once per task where the site's Apptainer can't mount a SIF (it then converts the whole image
# into a temporary folder for every exec: "Converting SIF file to temporary sandbox") ────────
TMPWORK= TMPF= APPT_TMP=
cleanup() {
  [ -z "$TMPWORK" ] || rm -rf "$TMPWORK"
  [ -z "$TMPF" ] || rm -f "$TMPF"
  if [ -n "$APPT_TMP" ] && [ -d "$APPT_TMP" ]; then chmod -R u+w "$APPT_TMP" 2>/dev/null; rm -rf "$APPT_TMP"; fi
}
trap cleanup EXIT
trap 'exit 143' TERM                        # so that the clean-up runs on scancel and time-outs too
trap 'exit 130' INT
IMG=$SIF                                    # what every exec runs: the SIF, or its unpacked copy
case $UNPACK in auto|0|1) ;; *) die "UNPACK must be auto, 0 or 1, got '$UNPACK'" ;; esac
if [ "$DRY_RUN" != 1 ]; then
  # node-local: the login node's $APPTAINER_TMPDIR (sbatch passes it on) would be shared storage
  t=${NODE_TMP:-${SLURM_TMPDIR:-${TMPDIR:-/tmp}}}
  { mkdir -p "$t" 2>/dev/null && [ -w "$t" ]; } || t=/tmp
  APPT_TMP=$t/glacier-apptainer.${SLURM_JOB_ID:-$$}.${SLURM_ARRAY_TASK_ID:-0}
  mkdir -p "$APPT_TMP" || die "cannot create $APPT_TMP (NODE_TMP=a node-local folder)"
  export APPTAINER_TMPDIR=$APPT_TMP SINGULARITY_TMPDIR=$APPT_TMP
fi
tmp_free() { df -Pk "$APPT_TMP" 2>/dev/null | awk 'NR == 2 { printf "%.0f GB free", $4 / 1048576 }'; }
converts() { grep -q "Converting SIF file to temporary sandbox" "$1" 2>/dev/null; }
unpack_image() {                            # the SIF -> APPT_TMP/image, once; then IMG is that
  local kb
  [ -d "$SIF" ] && return 0                 # SIF= is already a sandbox folder
  kb=$(df -Pk "$APPT_TMP" | awk 'NR == 2 { print $4 }')
  [ "${kb:-0}" -ge 8000000 ] || die "UNPACK: $APPT_TMP has $(tmp_free), the unpacked image" \
    "needs ~6 GB: NODE_TMP=<a node-local folder with space>, or UNPACK=0"
  echo "  unpacking $SIF into $APPT_TMP/image, once for this task ($(tmp_free)) ..."
  if ! "$CT" build --sandbox "$APPT_TMP/image" "$SIF" > "$APPT_TMP/unpack.log" 2>&1; then
    tail -5 "$APPT_TMP/unpack.log" >&2
    die "could not unpack $SIF ($CT build --sandbox); UNPACK=0 runs the SIF as it is"
  fi
  IMG=$APPT_TMP/image
}
[ "$UNPACK" = 1 ] && [ "$DRY_RUN" = 0 ] && unpack_image

# PRESET: a production of prod_presets.json (the file prodwizard.py plans with): its driver,
# options, events per job, stagger, LBT cache and file prefix, under what is set here.
PRESET_ARGS=()
if [ -n "$PRESET" ]; then
  if [ -z "$PRESETS" ]; then
    for f in "$HERE/prod_presets.json" "${SLURM_SUBMIT_DIR:-$PWD}/prod_presets.json" \
             "${SLURM_SUBMIT_DIR:-$PWD}/tools/prod_presets.json"; do
      [ -f "$f" ] && { PRESETS=$f; break; }
    done
  fi
  read_preset='import json, shlex, sys
f, name, config = sys.argv[1:4]
prods = json.load(open(f))["productions"]
if name not in prods:
    sys.exit("PRESET " + name + ": one of " + ", ".join(prods))
p = prods[name]
drv = {"auau": "jet-wake", "oo": "isr"}.get(p.get("prod"), p.get("driver") or "")
args = [a.replace("{CONFIG}", config) for a in p.get("args", [])]
q = shlex.quote
print("p_driver=%s p_events=%s p_stagger=%s p_lbt=%d p_tag=%s" % (
    q(drv), q(str(p.get("events_per_job", ""))), q(str(p.get("stagger", ""))),
    1 if p.get("lbt") else 0, q(p.get("tag_prefix") or "")))
print("PRESET_ARGS=(" + " ".join(map(q, args)) + ")")'
  if [ -n "$PRESETS" ] && command -v python3 > /dev/null; then
    out=$(python3 -c "$read_preset" "$PRESETS" "$PRESET" "$EXAMPLE/config") || die "PRESET: $PRESETS"
  elif [ "$DRY_RUN" != 1 ]; then
    out=$("$CT" exec "$IMG" python3 -c "$read_preset" "${PRESETS:-/opt/glacier/tools/prod_presets.json}" \
          "$PRESET" "$EXAMPLE/config") || die "PRESET: the image's prod_presets.json"
  else
    die "PRESET with DRY_RUN=1 needs prod_presets.json next to the script (or PRESETS=) and python3"
  fi
  eval "$out"
  [ -n "$DRIVER" ] || DRIVER=$p_driver
  [ -n "$EVENTS" ] || EVENTS=$p_events
  [ -n "$STAGGER" ] || STAGGER=$p_stagger
  [ -n "$TAG_PREFIX" ] || TAG_PREFIX=$p_tag
  [ "$p_lbt" = 1 ] || [ -n "$LBT_CACHE" ] || LBT_CACHE=none
fi

case $PROD in
  '')   ;;
  auau) [ -z "$DRIVER" ] || [ "$DRIVER" = jet-wake ] || die "PROD=auau is DRIVER=jet-wake; set only DRIVER" ;;
  oo)   [ -z "$DRIVER" ] || [ "$DRIVER" = isr ] || die "PROD=oo is DRIVER=isr; set only DRIVER" ;;
  *)    die "PROD must be auau or oo (the old names of DRIVER=jet-wake / isr), got '$PROD'" ;;
esac
[ -n "$DRIVER" ] || case $PROD in oo) DRIVER=isr ;; *) DRIVER=jet-wake ;; esac

# Per driver: its folder and script (and the folder's name before GLACIER 1.1.0), default
# campaign name, events per job and stagger, whether it uses LBT and a GPU, whether the
# deposition check applies, and whether its files go to stage 2 (hadronize.py).
#   folder      script                  folder <1.1.0       campaign       events stagger lbt gpu dep xml-set
case $DRIVER in
  jet-wake)    set -- prod_jet   run_prod_jet.py         prod_AuAu_0_10_jet AuAu_0_10_jet  45  12 1 1 1 1 ;;
  jet)         set -- prod_jet   run_prod_jet_single.py  prod_AuAu_0_10_jet single_jet     40  12 1 1 0 1 ;;
  jet-wake-2d) set -- prod_jet   run_prod_wake_2d.py     prod_AuAu_0_10_jet wake_2d       100   0 1 1 0 1 ;;
  vacuum)      set -- prod_jet   run_prod_vacuum.py      prod_AuAu_0_10_jet pp_vacuum     500   0 0 0 0 0 ;;
  hydro)       set -- prod_hydro run_prod.py             prod_AuAu_0_10     AuAu_0_10      25   0 0 1 0 0 ;;
  isr)         set -- prod_isr   run_prod_oo_isr.py      prod_OO_isr        OO_isr         60   0 0 1 0 1 ;;
  *)           die "DRIVER must be jet-wake, jet, jet-wake-2d, vacuum, hydro or isr, got '$DRIVER'" ;;
esac
D_DIR=$1 D_SCRIPT=$2 D_OLDDIR=$3 D_CAMP=$4 D_EVENTS=$5 D_STAGGER=$6 D_LBT=$7 D_GPU=$8 D_DEP=$9 D_XMLSET=${10}
set --
# the folder's own driver runs without --driver (the command of the images before 1.1.0)
case $D_DIR:$DRIVER in prod_jet:jet-wake|prod_hydro:hydro|prod_isr:isr) D_OWN=1 ;; *) D_OWN=0 ;; esac

: "${EVENTS:=$D_EVENTS}"
: "${STAGGER:=$D_STAGGER}"
[ -n "$LBT_CACHE" ] || [ "$D_LBT" = 0 ] || LBT_CACHE=/work/lbt_cache/lbt_tables_v1.bin
if [ -z "$CHECK_DEPOSITION" ]; then CHECK_DEPOSITION=$D_DEP
elif [ "$CHECK_DEPOSITION" = 1 ] && [ "$D_DEP" = 0 ]; then
  warn "CHECK_DEPOSITION=1: only jet-wake jobs count droplets; off for $DRIVER"; CHECK_DEPOSITION=0
fi
case $CHECK_DEPOSITION in 0|1) ;; *) die "CHECK_DEPOSITION must be 0 or 1" ;; esac
if [ "$D_GPU" = 1 ]; then : "${P:=10}"; else : "${P:=$CPUS}"; fi

# ── Input files: a name in the image's config/, a file here (bound read-only), or a container path
WORK_ABS=$WORK; [ -d "$WORK" ] && WORK_ABS=$(cd "$WORK" && pwd -P)
IN_BINDS=()                                 # host folders of XML/GRID/HADRONIZE_XML -> /glacier_in/N
resolve() {                                 # $1: the value, $2: the setting -> $r (in the container)
  local v=$1 a d i
  case $v in
    */*) if [ -f "$v" ]; then
           a=$(cd "$(dirname "$v")" && pwd -P)/$(basename "$v"); d=${a%/*}
           case $a in "$WORK_ABS"/*) r=/work/${a#"$WORK_ABS"/}; return ;; esac
           for i in "${!IN_BINDS[@]}"; do
             [ "${IN_BINDS[i]%%:*}" = "$d" ] && { r=/glacier_in/$i/${a##*/}; return; }
           done
           i=${#IN_BINDS[@]}; IN_BINDS+=("$d:/glacier_in/$i:ro"); r=/glacier_in/$i/${a##*/}
         else
           r=$v                             # a path inside the container (/opt/..., /xml/...)
         fi ;;
    *)   r=$EXAMPLE/config/$v
         [ ! -f "$v" ] || warn "$2=$v: a bare name is the image's $r, not the $v in this" \
           "folder ($PWD); for that file write $2=./$v" ;;
  esac
}

# ── The driver's options: the preset's, XML/GRID/HADRONIZE_XML/XML_SET, EXTRA_ARGS, then those after --
# shellcheck disable=SC2206  # EXTRA_ARGS: split into the driver's options, as before 1.2.0
EARGS=($EXTRA_ARGS)
ARGS=(${PRESET_ARGS[@]+"${PRESET_ARGS[@]}"} ${EARGS[@]+"${EARGS[@]}"} ${DARGS[@]+"${DARGS[@]}"})
hasarg() { local a; for a in ${ARGS[@]+"${ARGS[@]}"}; do case $a in "$1"|"$1"=*) return 0 ;; esac; done; return 1; }
argval() {                                  # the last value of option $1 ('' if absent)
  local v= i n=${#ARGS[@]}
  for ((i = 0; i < n; i++)); do
    case ${ARGS[i]} in
      "$1")   v=${ARGS[i+1]:-} ;;
      "$1"=*) v=${ARGS[i]#*=} ;;
    esac
  done
  printf '%s' "$v"
}
FILE_ARGS=()                                # the files the image is asked about
FILE_OPTS=()                                # --user-xml, --grid, --hadronize-xml from the settings
XML_SHOW=
for pair in "XML --user-xml" "GRID --grid" "HADRONIZE_XML --hadronize-xml"; do
  set -- $pair
  val=${!1}
  if [ -n "$val" ]; then
    hasarg "$2" && die "$1=$val and $2 among the driver's options: give one"
    [ "$1" = GRID ] && [ "$DRIVER" = vacuum ] && die "GRID: the vacuum driver has no hydro grid"
    resolve "$val" "$1"
    FILE_OPTS+=("$2" "$r"); FILE_ARGS+=("$r")
    [ "$1" = XML ] && XML_SHOW=$r
  elif hasarg "$2"; then
    FILE_ARGS+=("$(argval "$2")")
  fi
done
set --
ARGS=(${PRESET_ARGS[@]+"${PRESET_ARGS[@]}"} ${FILE_OPTS[@]+"${FILE_OPTS[@]}"} ${EARGS[@]+"${EARGS[@]}"}
      ${DARGS[@]+"${DARGS[@]}"})
if [ -n "$XML_SET" ]; then
  [ "$D_XMLSET" = 1 ] || die "XML_SET: the $DRIVER driver has no --xml-set"
  set -f                                    # split at spaces and ';', no file-name globbing
  for e in ${XML_SET//;/ }; do
    case $e in *?=*) ARGS+=(--xml-set "$e") ;; *) die "XML_SET: '$e' is not PATH=VALUE" ;; esac
  done
  set +f
fi

# O+O with LBT (--eloss matter+lbt) shares LBT's tables like the jet drivers
if [ -z "$LBT_CACHE" ] && [ "$DRIVER" = isr ]; then
  case $(argval --eloss) in *lbt*) LBT_CACHE=/work/lbt_cache/lbt_tables_v1.bin ;; esac
fi

# The campaign's name: given, else from XML= (its file name and the driver), else the
# preset's name, else the driver's.
if [ -z "$CAMPAIGN" ]; then
  if [ -n "$XML" ]; then
    x=${XML##*/}; x=${x%.xml}
    case $x in *_"$DRIVER") CAMPAIGN=$x ;; *) CAMPAIGN=${x}_$DRIVER ;; esac
  elif [ -n "$PRESET" ]; then
    CAMPAIGN=$PRESET
  else
    CAMPAIGN=$D_CAMP
  fi
fi
case $CAMPAIGN in .*|-*|*[!A-Za-z0-9._-]*|'') die "CAMPAIGN '$CAMPAIGN': use letters, digits, '.', '_', '-'" ;; esac
case $TAG_PREFIX in
  ''|?*_seed) case $TAG_PREFIX in .*|-*|*[!A-Za-z0-9._-]*) die "TAG_PREFIX '$TAG_PREFIX': use letters, digits, '.', '_', '-'" ;; esac ;;
  *) die "TAG_PREFIX '$TAG_PREFIX': must end in _seed, e.g. PbPb_0_30_seed" ;;
esac
for v in P NJOBS EVENTS SEED_BASE; do
  case ${!v} in ''|*[!0-9]*|0) die "$v must be a positive integer, got '${!v}'" ;; esac
done
case $STAGGER in ''|*[!0-9]*) die "STAGGER must be whole seconds, got '$STAGGER'" ;; esac
case $MUSIC_CUDA_SYNC in block|yield|spin|auto) ;; *) die "MUSIC_CUDA_SYNC: block, yield, spin or auto" ;; esac
case $USE_MPS in 0|1) ;; *) die "USE_MPS must be 0 or 1" ;; esac
case $HADRONIZE in 0|1) ;; *) die "HADRONIZE must be 0 or 1" ;; esac
case $MANIFEST in check|warn|off) ;; *) die "MANIFEST must be check, warn or off" ;; esac
: "${LBT_CACHE:=none}"

# Events per job against the reuse: every background (hydro event) gets its full share of jets,
# every pT-hat window its share of events.  The drivers check it too, but only once a job runs.
gcd() { local a=$1 b=$2 t; while [ "$b" -gt 0 ]; do t=$((a % b)); a=$b; b=$t; done; echo "$a"; }
bins=$(argval --pthat-bins); reuse=$(argval --reuse); jpb=$(argval --jets-per-bin)
K=1; if [ -n "$bins" ]; then IFS=, read -ra w <<< "$bins"; K=${#w[@]}; fi
case ${reuse:-1} in *[!0-9]*) reuse=1 ;; esac; R=${reuse:-1}
case ${jpb:-1} in *[!0-9]*) jpb=1 ;; esac; J=${jpb:-1}
mult=1; why=
case $DRIVER in
  jet-wake|jet-wake-2d)
    if [ -n "$bins" ]; then
      [ "$R" = 1 ] || die "--pthat-bins sets --reuse itself (windows x --jets-per-bin): drop --reuse $R"
      mult=$((K * J)); why="$K pT-hat windows x $J jets per window per background"
    else mult=$R; why="--reuse $R"; fi ;;
  jet)    mult=$((K * R / $(gcd "$K" "$R"))); why="the $K pT-hat window(s) and --reuse $R" ;;
  vacuum) mult=$K; why="$K pT-hat windows" ;;
  isr)    mult=$R; why="--reuse $R" ;;
esac
[ $((EVENTS % mult)) -eq 0 ] ||
  die "EVENTS=$EVENTS is not a multiple of $mult ($why): set EVENTS to a multiple of $mult"

# Setups that don't fit together (config/README.md): warnings, the driver runs them anyway.
uxml=$(argval --user-xml); ux=${uxml##*/}; ugrid=$(argval --grid)
case $DRIVER:$ux in
  vacuum:pp*|*:) ;;
  vacuum:*)       warn "vacuum with $ux: the p+p reference takes a PP19 file (pp19_200.xml, pp19_5020.xml, ...); an A+A XML runs Matter in vacuum with its own Q0" ;;
  isr:*isr*)      ;;
  isr:*)          warn "isr with $ux: the ISR driver needs an ISR setup (OO_MCGlauber_MUSIC_isr.xml, pp200_isr_*.xml)" ;;
  *:*isr*)        warn "$DRIVER with $ux: an ISR setup is for DRIVER=isr" ;;
  jet-wake-2d:*SIMS_2d*) ;;
  jet-wake-2d:*)  warn "jet-wake-2d with $ux: the 2+1D driver expects a 2D chain (AuAu_SIMS_2d_AA22_v2.xml)" ;;
  hydro:*_jet*|hydro:*ZJet*) warn "hydro with $ux: a jet setup; the hydro driver runs its medium only" ;;
esac
if [ -n "$ux" ] && [ -z "$ugrid" ] && [ "$DRIVER" != vacuum ]; then
  case $ux in
    PbPb*)          warn "$ux without GRID: Pb+Pb takes grid_PbPb.yaml (GRID=grid_PbPb.yaml)" ;;
    OO_5360*|NeNe*) [ "$DRIVER" = isr ] || warn "$ux without GRID: O+O and Ne+Ne take grid_oo.yaml (GRID=grid_oo.yaml)" ;;
  esac
fi

# Stage 2 needs files to hadronize: jet-wake's particlize files, isr's (unless switched off).
if [ "$HADRONIZE" = 1 ]; then
  case $DRIVER in
    jet-wake) wp=$(argval --write-particlize)
              { [ -n "$wp" ] && [ "$wp" != none ]; } ||
                die "HADRONIZE=1: jet-wake writes particlize files only with --write-particlize jet|both" ;;
    isr)      ! hasarg --no-particlize && ! hasarg --reuse ||
                die "HADRONIZE=1: isr with --no-particlize (or --reuse) writes nothing for stage 2" ;;
    *)        die "HADRONIZE=1: $DRIVER hadronizes in the job; there is no stage 2" ;;
  esac
fi

# ── GPU, threads: OMP_THREADS, else the task's CPUs shared equally between the P jobs ──
case $OMP_THREADS in ''|*[!0-9]*|0) [ -z "$OMP_THREADS" ] || die "OMP_THREADS must be a positive integer, got '$OMP_THREADS'" ;; esac
if [ -n "$OMP_THREADS" ]; then
  OMP=$OMP_THREADS OMP_HOW="OMP_THREADS"
  [ $(( P * OMP )) -le "$CPUS" ] || echo "slurm_prod_array.sh: note: $P jobs x $OMP threads = $(( P * OMP ))" \
    "on $CPUS CPUs: the jobs' OpenMP bursts share the cores (oversubscribed on purpose?)" >&2
else
  OMP=$(( CPUS / P )); [ "$OMP" -ge 1 ] || OMP=1
  OMP_HOW="$CPUS CPUs / $P jobs"
fi
if [ "$D_GPU" = 1 ]; then
  [ "$P" -le "$CPUS" ] || die "P=$P jobs but only $CPUS CPUs (--cpus-per-task)"
  [ "$OMP" -ge 2 ] || warn "$OMP thread(s) per job; at least 2 are recommended (string" \
    "deposition and freeze-out search run in OpenMP bursts): lower P, raise --cpus-per-task," \
    "or OMP_THREADS=2"
else
  [ "$USE_MPS" = 0 ] || { warn "USE_MPS: $DRIVER uses no GPU; off"; USE_MPS=0; }
  gpus=${SLURM_JOB_GPUS:-${SLURM_STEP_GPUS:-}}
  [ -z "$gpus" ] ||
    warn "$DRIVER uses no GPU, but this task has one ($gpus): submit with --gres=none (or to a CPU partition)"
fi

# ── Work folder, seeds ───────────────────────────────────────────────────────────────
[ "$DRY_RUN" = 0 ] && { mkdir -p "$WORK/$CAMPAIGN" || die "cannot create $WORK/$CAMPAIGN"; }
WORK_ABS=$WORK; [ -d "$WORK" ] && WORK_ABS=$(cd "$WORK" && pwd -P)

# LBT's table cache: a file inside the container.  Under /work its directory is created here;
# elsewhere (e.g. node-local scratch bound with BINDS) it must exist.  The first job writes the
# file (atomically), the others map it read-only.
lbt_env=
if [ "$LBT_CACHE" != none ]; then
  case $LBT_CACHE in
    /work/*) [ "$DRY_RUN" = 0 ] && { mkdir -p "$WORK/$(dirname "${LBT_CACHE#/work/}")" ||
               die "cannot create the LBT cache directory"; } ;;
  esac
  lbt_env=",LBT_TABLE_CACHE=$LBT_CACHE"
fi

case $SEED_MODE in
  registry)
    FIRST_SEED=0
    # The registry's flock must work across nodes.  Node-local or missing locks show in
    # the mount options; a lock that is refused outright, by a test lock.
    if [ "$DRY_RUN" = 0 ] && command -v findmnt > /dev/null; then
      read -r fstype opts < <(findmnt -n -o FSTYPE,OPTIONS -T "$WORK/$CAMPAIGN")
      bad=
      case $fstype in
        lustre) case ,$opts, in *,localflock,*|*,noflock,*) bad=1 ;; esac ;;
        nfs*)   case ,$opts, in *,nolock,*|*,local_lock=flock,*|*,local_lock=all,*) bad=1 ;; esac ;;
      esac
      [ -z "$bad" ] || die "$WORK is $fstype mounted with '$opts': file locks don't hold" \
        "across nodes, so tasks could draw the same seed. Use SEED_MODE=ranges, or a WORK" \
        "on a file system with cluster-wide locks."
    fi
    # flock(1) takes the same flock(2) lock as the runner.
    if [ "$DRY_RUN" = 0 ] && command -v flock > /dev/null; then
      flock -x -w 60 "$WORK/$CAMPAIGN/seeds_used.tsv" true 2>/dev/null ||
        die "a file lock on $WORK/$CAMPAIGN/seeds_used.tsv fails; use SEED_MODE=ranges"
    fi ;;
  ranges)
    FIRST_SEED=$(( SEED_BASE + TASK * NJOBS )) ;;
  *) die "SEED_MODE must be registry or ranges, got '$SEED_MODE'" ;;
esac

# ── Ask the image: its layout (run_jobs.sh --driver since GLACIER 1.1.0), the driver, the
# input files (and their checksums, for the manifest), the build ───────────────────────
if [ "$DRY_RUN" = 2 ] && [ ! -d "$WORK" ]; then
  TMPWORK=$(mktemp -d) || die "mktemp"; bind_work=$TMPWORK   # --check creates nothing in WORK
else
  bind_work=$WORK
fi
join() { local IFS=,; echo "$*"; }
binds=$(join "$bind_work:/work" ${IN_BINDS[@]+"${IN_BINDS[@]}"} ${BINDS:+"$BINDS"})

PROD_DIR=$EXAMPLE/$D_DIR LAYOUT=new BUILD=unknown TAGP=yes
declare -A SHA=()
if [ "$DRY_RUN" != 1 ]; then
  probe='E=$1 NEW=$2 OLD=$3 S=$4; shift 4
if [ -f "$E/common/run_jobs.sh" ] && [ -d "$E/$NEW" ]; then echo "layout new $E/$NEW"; D=$E/$NEW
else echo "layout old $E/$OLD"; D=$E/$OLD; fi
[ -f "$D/$S" ] && echo "script ok" || echo "script missing"
grep -qF "TAG_PREFIX:-" "$D/run_jobs.sh" 2>/dev/null && echo "tagprefix yes" || echo "tagprefix no"
b=$(sha256sum /opt/X-SCAPE/BUILD_INFO.txt 2>/dev/null | cut -c1-16); echo "build ${b:-unknown}"
cd "$D" 2>/dev/null || exit 0
for f in "$@"; do
  if [ -f "$f" ]; then echo "file $(sha256sum "$f" | cut -c1-16) $f"; else echo "file missing $f"; fi
done'
  if ! info=$("$CT" exec --bind "$binds" "$IMG" sh -c "$probe" sh "$EXAMPLE" "$D_DIR" "$D_OLDDIR" \
               "$D_SCRIPT" ${FILE_ARGS[@]+"${FILE_ARGS[@]}"} 2> "$APPT_TMP/probe.err"); then
    tail -5 "$APPT_TMP/probe.err" >&2; die "cannot run $SIF ($CT exec)"
  fi
  if [ "$UNPACK" = auto ] && [ "$IMG" = "$SIF" ] && converts "$APPT_TMP/probe.err"; then
    if [ "$DRY_RUN" = 0 ]; then
      echo "  this site's $CT converts the SIF on every exec: unpacking it once (UNPACK=1 skips this test)"
      unpack_image
    else
      warn "this site's $CT converts the SIF to a temporary folder on every exec (~5 GB, ~1 min):" \
        "the tasks will unpack it once each to node-local disk (UNPACK=auto; UNPACK=1 at once)"
    fi
  fi
  missing=
  while read -r k a b; do
    case $k in
      layout)    LAYOUT=$a; PROD_DIR=$b ;;
      script)    [ "$a" = ok ] || die "$SIF has no $D_SCRIPT in $PROD_DIR (DRIVER=$DRIVER)" ;;
      tagprefix) [ "$a" = yes ] || TAGP=no ;;
      build)     BUILD=$a ;;
      file)      if [ "$a" = missing ]; then missing+=" $b"; else SHA[$b]=$a; fi ;;
    esac
  done <<< "$info"
  [ -z "$missing" ] || die "not found in the container (from $PROD_DIR):$missing" \
    "(XML=, GRID=, HADRONIZE_XML= look a name up in $EXAMPLE/config/; among the driver's options" \
    "a name is relative to $PROD_DIR; a file of yours needs a path, e.g. ./my.xml, on a file system the compute nodes see)"
  [ -z "$TAG_PREFIX" ] || [ "$TAGP" = yes ] ||
    die "TAG_PREFIX: run_jobs.sh in $SIF replaces it with its own (needs js-contrib of" \
        "2026-10-16 or later); unset it or use a newer image"
fi

# The runner and the driver.  Before GLACIER 1.1.0 run_jobs.sh has no --driver: there the
# hydro folder's runner runs the driver given as PROD_SCRIPT (the way of those images).
run_env= run_opts=()
if [ "$D_OWN" = 0 ]; then
  if [ "$LAYOUT" = new ]; then
    run_opts+=(--driver "$DRIVER")
  else
    case $DRIVER in jet|jet-wake-2d|vacuum) ;; *) die "DRIVER=$DRIVER: not in this image" ;; esac
    warn "this image's run_jobs.sh has no --driver (before GLACIER 1.1.0): running" \
      "$PROD_DIR/$D_SCRIPT as PROD_SCRIPT; without TAG_PREFIX its files are named AuAu_0_10_..."
    run_env=",PROD_SCRIPT=$PROD_DIR/$D_SCRIPT"
    PROD_DIR=${PROD_DIR%/*}/prod_AuAu_0_10
  fi
fi
[ "$USE_MPS" = 1 ] && run_opts+=(--mps)
[ "$STAGGER" -gt 0 ] && run_opts+=(--stagger "$STAGGER")

TAG=$(printf "t%03d" "$TASK")
OUTDIR=/work/$CAMPAIGN/$TAG
tp_env=${TAG_PREFIX:+,TAG_PREFIX=$TAG_PREFIX}
# The MPS daemon's sockets go to node-local /tmp (short path, per SLURM job).
export MPS_DIR=/tmp/xscape-mps.${SLURM_JOB_ID:-$$}.$TASK
envs="OMP_NUM_THREADS=$OMP,OMP_WAIT_POLICY=passive,MPS_DIR=$MPS_DIR,MUSIC_CUDA_SYNC=$MUSIC_CUDA_SYNC$lbt_env$tp_env$run_env"
nv=(); [ "$D_GPU" = 1 ] && nv=(--nv)
cmd=("$CT" exec ${nv[@]+"${nv[@]}"} --env "$envs" --pwd "$PROD_DIR" --bind "$binds" "$IMG"
  ./run_jobs.sh -j "$P" ${run_opts[@]+"${run_opts[@]}"} --campaign "${CAMPAIGN}_$TAG"
    "$NJOBS" "$EVENTS" "$FIRST_SEED" "$OUTDIR" ${ARGS[@]+"${ARGS[@]}"})

# ── The campaign's manifest: what makes its files, written once; a resubmission must match ──
mf_line() { printf '%s=%q\n' "$1" "$2"; }
manifest() {
  local f
  mf_line DRIVER "$DRIVER"
  mf_line EVENTS "$EVENTS"
  mf_line DRIVER_ARGS "$(printf '%q ' ${ARGS[@]+"${ARGS[@]}"})"
  for f in ${FILE_ARGS[@]+"${FILE_ARGS[@]}"}; do mf_line FILE_SHA256 "$f ${SHA[$f]:-?}"; done
  mf_line TAG_PREFIX "$TAG_PREFIX"
  mf_line SEED_MODE "$SEED_MODE"
  [ "$SEED_MODE" = ranges ] && mf_line SEED_BASE "$SEED_BASE"
  mf_line IMAGE_BUILD "$BUILD"
  mf_line INFO_SIF "$SIF"
  mf_line INFO_IN_BINDS "$(join ${IN_BINDS[@]+"${IN_BINDS[@]}"})"
  mf_line INFO_HADRONIZE_XML "$(argval --hadronize-xml)"
  mf_line INFO_WRITTEN "task $TASK, job ${SLURM_ARRAY_JOB_ID:-${SLURM_JOB_ID:-none}}, $(date +%F\ %T), $(hostname)"
}
MF=$WORK/$CAMPAIGN/campaign.env
check_manifest() {                          # $1: this submission's manifest file
  local d
  d=$(diff <(grep -v '^INFO_' "$MF") <(grep -v '^INFO_' "$1")) && return 0
  echo "slurm_prod_array.sh: $MF (the campaign's settings, < ) differs from this submission's ( > ):" >&2
  echo "$d" | grep '^[<>]' >&2
  [ "$MANIFEST" = warn ] && { warn "MANIFEST=warn: running anyway"; return 0; }
  die "one campaign, one set of settings (finished jobs are skipped by seed and event count" \
      "alone, so other settings would mix into it): use another CAMPAIGN, or MANIFEST=warn"
}

# ── Report ───────────────────────────────────────────────────────────────────────────
echo "[$(date +%F\ %T)] task $TASK on $(hostname): $DRIVER, $P jobs at once, OMP_NUM_THREADS=$OMP ($OMP_HOW)," \
     "$NJOBS jobs x $EVENTS events, seeds: $SEED_MODE$([ "$FIRST_SEED" -gt 0 ] && echo " from $FIRST_SEED")"
[ -n "$MODULES" ] && echo "  modules: $MODULES ($CT)"
[ -n "$APPT_TMP" ] && echo "  node-local temp: $APPT_TMP ($(tmp_free))$([ "$IMG" != "$SIF" ] && echo ", the image unpacked there")"
echo "  image $SIF$([ "$BUILD" != unknown ] && echo " (build $BUILD)"); OUTDIR $WORK/$CAMPAIGN/$TAG;" \
     "GPU(s): $([ "$D_GPU" = 1 ] && echo "${CUDA_VISIBLE_DEVICES:-all visible}" || echo "none (CPU driver)")"
lbt_show=${lbt_env:+$LBT_CACHE}
echo "  MUSIC_CUDA_SYNC=$MUSIC_CUDA_SYNC, LBT cache: ${lbt_show:-off}," \
     "stagger ${STAGGER} s, MPS $([ "$USE_MPS" = 1 ] && echo on || echo off)"
ux_show=${XML_SHOW:-$uxml}; [ -n "$ux_show" ] || ux_show="the driver's default"
echo "  user XML: $ux_show"
echo "  driver options: $( [ ${#ARGS[@]} -gt 0 ] && printf '%q ' "${ARGS[@]}" || echo '(none)')"
[ -n "$PRESET" ] && echo "  preset $PRESET ($PRESETS)"
[ -n "$TAG_PREFIX" ] && echo "  TAG_PREFIX $TAG_PREFIX"
[ "$D_GPU" = 1 ] && command -v nvidia-smi > /dev/null && nvidia-smi -L 2>/dev/null | sed 's/^/  /'

# Stage 2: the first task submits slurm_hadronize.sh for the same array, each of its tasks
# waiting for its stage-1 task to finish successfully (aftercorr).
had_cmd=()
if [ "$HADRONIZE" = 1 ]; then
  if [ -z "$HAD_SCRIPT" ]; then
    for f in "$HERE/slurm_hadronize.sh" "${SLURM_SUBMIT_DIR:-$PWD}/slurm_hadronize.sh" \
             "${SLURM_SUBMIT_DIR:-$PWD}/tools/slurm_hadronize.sh"; do
      [ -f "$f" ] && { HAD_SCRIPT=$f; break; }
    done
  fi
  [ -f "$HAD_SCRIPT" ] || die "HADRONIZE=1: slurm_hadronize.sh not found (HAD_SCRIPT=...)"
  arr=${SLURM_ARRAY_TASK_MIN:-0}-${SLURM_ARRAY_TASK_MAX:-$TASK}${SLURM_ARRAY_TASK_STEP:+:$SLURM_ARRAY_TASK_STEP}
  # shellcheck disable=SC2206  # HAD_SBATCH: split into sbatch's options
  had_cmd=(sbatch --parsable --dependency="aftercorr:${SLURM_ARRAY_JOB_ID:-<this job>}"
           --kill-on-invalid-dep=yes --array="$arr" $HAD_SBATCH "$HAD_SCRIPT")
fi

if [ "$DRY_RUN" != 0 ]; then
  echo "dry run: nothing is created or started; task $TASK would run"
  printf '%q ' "${cmd[@]}"; echo
  [ "$CHECK_DEPOSITION" = 1 ] && echo "and then the deposition check over $WORK/$CAMPAIGN/$TAG"
  [ ${#had_cmd[@]} -gt 0 ] && { echo "and the first task submits stage 2:"; printf '%q ' "${had_cmd[@]}"; echo; }
  if [ "$DRY_RUN" = 2 ]; then
    TMPF=$(mktemp) || die mktemp; manifest > "$TMPF"
    if [ -f "$MF" ] && [ "$MANIFEST" != off ]; then
      echo "the campaign's settings ($MF):"; check_manifest "$TMPF" && echo "  match"
    fi
    echo "the runner's dry run in the image:"
    # the same command without --nv and with run_jobs.sh --dry-run
    dcmd=("$CT" exec --env "$envs" --pwd "$PROD_DIR" --bind "$binds" "$IMG"
          ./run_jobs.sh --dry-run -j "$P" ${run_opts[@]+"${run_opts[@]}"} --campaign "${CAMPAIGN}_$TAG"
          "$NJOBS" "$EVENTS" "$FIRST_SEED" "$OUTDIR" ${ARGS[@]+"${ARGS[@]}"})
    "${dcmd[@]}" 2>&1 | awk '/^job / { if (++n > 2) next } { print "  " $0 }
                              END { if (n > 2) print "  ... and " n - 2 " more jobs" }'
    [ "${PIPESTATUS[0]}" = 0 ] || die "the runner's dry run failed (above)"
  fi
  exit 0
fi

# ── Run ──────────────────────────────────────────────────────────────────────────────
if [ "$MANIFEST" != off ]; then
  TMPF=$WORK/$CAMPAIGN/.campaign.env.$TAG.$$
  manifest > "$TMPF" || die "cannot write $TMPF"
  if ln "$TMPF" "$MF" 2>/dev/null; then              # atomic: the first task's settings win
    echo "  wrote the campaign's settings: $MF"
  elif [ ! -f "$MF" ]; then                          # a file system without hard links
    cp "$TMPF" "$MF" || die "cannot write $MF"
  fi
  check_manifest "$TMPF"
  rm -f "$TMPF"; TMPF=
fi

if [ ${#had_cmd[@]} -gt 0 ] && [ "$TASK" = "${SLURM_ARRAY_TASK_MIN:-$TASK}" ]; then
  export SIF WORK CAMPAIGN BINDS EXAMPLE MODULES
  [ -n "$HAD_ARGS" ] && export HAD_ARGS
  if id=$(env -u CUDA_VISIBLE_DEVICES "${had_cmd[@]}"); then
    echo "  stage 2: submitted job $id ($HAD_SCRIPT, --array=$arr, after this array's tasks)"
    echo "${SLURM_ARRAY_JOB_ID:-?} -> $id $(date +%F\ %T)" >> "$WORK/$CAMPAIGN/stage2_jobs.txt"
  else
    warn "stage 2 could not be submitted; run it by hand: CAMPAIGN=$CAMPAIGN sbatch --array=$arr $HAD_SCRIPT"
  fi
fi

"${cmd[@]}"
rc=$?
echo "[$(date +%F\ %T)] task $TASK: run_jobs.sh exited with $rc"

# After the jobs: how many are complete, and (jet-wake) the per-job deposition check: once in
# ~250 jobs a whole job's jets lost almost no energy, with no warning in its log
# (docs/notes/REPORT_FINAL_OPTIM.md section 4).  Report only; tools/check_deposition.py does
# the same over a whole campaign.
"$CT" exec --bind "$binds" "$IMG" python3 - "$OUTDIR" "$EVENTS" "$NJOBS" "$CHECK_DEPOSITION" <<'PY'
import glob, json, statistics, sys
outdir, events, njobs, dep = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4] == "1"
done, rows = 0, []
for p in glob.glob(f"{outdir}/*.json"):
    try:
        j = json.load(open(p))
    except (OSError, ValueError):
        continue
    if not isinstance(j, dict) or "events_written" not in j:
        continue
    s, pz = j.get("events_skipped", 0) or 0, j.get("particlize_events_written")
    if j["events_written"] + s == events and (pz is None or pz + s == events):
        done += 1
    if dep and j.get("droplets_total") is not None and j.get("events_written"):
        rows.append((j["droplets_total"] / j["events_written"], p))
print(f"jobs complete: {done} of {njobs}")
if not dep:
    sys.exit(0)
if len(rows) < 3:
    print(f"deposition check: {len(rows)} finished job(s), too few to compare")
    sys.exit(0)
med = statistics.median(r for r, _ in rows)
bad = [(r, p) for r, p in sorted(rows) if r < 0.5 * med]
print(f"deposition check: {len(rows)} jobs, median {med:.1f} droplets per event, "
      f"{len(bad)} below half of it")
for r, p in bad:
    print(f"  REDO {p}: {r:.1f} droplets per event (move its files away and resubmit)")
PY
exit $rc
