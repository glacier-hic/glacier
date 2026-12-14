#!/bin/bash
# smoke_wheel.sh ENV OUT -- the smoke suite of an installed GLACIER Mac environment (test_wheel.sh
# runs it after the Au+Au comparison; about 15 minutes on an M3 Max).
#
#   ./smoke_wheel.sh ~/.venvs/glacier-0.2.0 /tmp/smoke      # SMOKE_NET=0: skip the OSDF notebook
#
# One line per check in OUT/smoke_results.tsv (name, expected, exit status, seconds, ok/FAIL);
# exit 1 if any check failed. "stop" means the check must refuse with exit status 3 (glacier-run's
# and runJetscape's checks) and run nothing.
#   commands   import pelicanfs and google_crc32c; glacier-selftest; --help of every glacier-* (and its old xscape-* name)
#              command, with its own name in the usage line
#   copies     glacier-examples and glacier-utils into new directories; neither overwrites
#   checks     runJetscape in an empty directory stops; glacier-run of the unchanged
#              examples/pythonic/oo_workflow.xml (one event) runs
#   test XMLs  one event of each X-SCAPE test XML in share/xscape/config with glacier-run: the
#              ones in RUNS run, every other one stops with its reason
#   examples   one event of each example script that runs X-SCAPE, from the glacier-examples copy,
#              including the multi_hard ones (Au+Au with extras, Ne+Ne 5.36 TeV with a trigger,
#              O+O 5.36 TeV minimum bias through run_jobs.sh, watched by glacier-jobmon);
#              glacier-run-jobs --dry-run (also --driver), glacier-prod --list and a driver's
#              --help; the Au+Au event as HepMC3 (glacier-to-hepmc3), its graphs checked
#   glacier-analysis  the guide's step 6: a clone (GLACIER_ANALYSIS=DIR, or the old JS_ANALYSIS:
#              yours; else a fresh clone at the test fixture's commit in glacier.lock.toml) in the
#              environment: env/check_env.py,
#              analysis/tutorials/first_event.py on oo_workflow's event (the first event),
#              wake_hadrons.py --help, analysis/bulk/bulk_obs.py on the O+O campaign.  No
#              tutorial notebooks (left out of every test until their refresh)
#   notebooks  pythonic/oo_workflow.ipynb and (SMOKE_NET=1, the default) oo_analysis.ipynb,
#              which streams from the OSDF
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ENV=$(cd "${1:?ENV (the environment)}" && pwd)
OUT=${2:?OUT}
rm -rf "$OUT"; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
unset XSCAPE JETSCAPE_BUILD XSCAPE_DATA_DIR HYDROPROGRAMPATH LBT_TABLES_PATH MUSIC_METALLIB \
      MUSIC_EOS_TABLE PYTHIA8DATA DYLD_LIBRARY_PATH PYTHONPATH CONDA_PREFIX CONDA_DEFAULT_ENV
export PATH=$ENV/bin:/usr/bin:/bin:/usr/sbin:/sbin MPLBACKEND=Agg
. "$ENV/bin/activate"
TREE=$(python -c 'import xscape; print(xscape.TREE)')
R=$OUT/smoke_results.tsv
printf 'check\texpected\texit\tseconds\tresult\n' > "$R"
FAILED=0

# check NAME EXPECT DIR CMD...: run CMD in DIR (log OUT/logs/NAME.log, 20 min at most);
# EXPECT an exit status (0: success), or stop (exit 3)
mkdir -p "$OUT/logs"
check() {
  local name=$1 expect=$2 dir=$3; shift 3
  local t0=$SECONDS rc
  (cd "$dir" && perl -e 'alarm 1200; exec @ARGV' "$@") > "$OUT/logs/$name.log" 2>&1
  rc=$?
  local want=$expect; [ "$expect" = stop ] && want=3
  local res=ok; [ "$rc" = "$want" ] || { res=FAIL; FAILED=1; }
  printf '%s\t%s\t%s\t%s\t%s\n' "$name" "$expect" "$rc" "$((SECONDS - t0))" "$res" | tee -a "$R"
}
# grep_log NAME PATTERN: the log of check NAME has PATTERN (else the check fails)
grep_log() {
  if ! grep -qE "$2" "$OUT/logs/$1.log"; then
    printf '%s\t%s\t-\t-\tFAIL\n' "$1: log lacks /$2/" "-" | tee -a "$R"; FAILED=1
  fi
}

echo "== commands"
check imports 0 "$OUT" python -c 'import pelicanfs, google_crc32c, fsspec; fsspec.filesystem("osdf")'
check selftest 0 "$OUT" glacier-selftest
for c in runJetscape glacier-run glacier-fetch-data glacier-examples glacier-utils glacier-osdf \
         glacier-upload-follow glacier-jobmon glacier-prodwizard glacier-h5-inspect \
         glacier-check-deposition glacier-gcs; do
  case $c in
    runJetscape) check "help_$c" 0 "$OUT" bash -c "$c --help; true" ;;   # X-SCAPE's own --help
    glacier-run) check "help_$c" 0 "$OUT" bash -c "$c -h" ;;
    glacier-gcs) check "help_$c" 0 "$OUT" env JS_GCS_NO_ENV=1 bash -c "$c --help" ;;   # (else it makes its environment in ~/.cache/js_gcs)
    *) check "help_$c" 0 "$OUT" bash -c "$c --help"; grep_log "help_$c" "usage: $c" ;;
  esac
done
# the names up to js-contrib v1.9 still run the same commands (after a note), until GLACIER 2.0
for c in xscape-run xscape-fetch-data xscape-examples xscape-utils xscape-osdf xscape-h5-inspect \
         xscape-run-jobs; do
  case $c in
    xscape-run) check "old_name_$c" 0 "$OUT" bash -c "$c -h" ;;
    *) check "old_name_$c" 0 "$OUT" bash -c "$c --help" ;;
  esac
  grep_log "old_name_$c" "since GLACIER 1.0"
done

echo "== copies"
check examples 0 "$OUT" glacier-examples "$OUT/ex"                # -> ex/production, ex/examples
check examples_again 1 "$OUT" glacier-examples "$OUT/ex"          # never overwrites
check utils 0 "$OUT" glacier-utils "$OUT/utils"
check utils_again 1 "$OUT" glacier-utils "$OUT/utils"         # never overwrites
[ -f "$OUT/utils/jobmon.py" ] && [ -f "$OUT/utils/remote_transfer/js_osdf.py" ] \
  || { printf 'utils copy: files\t-\t-\t-\tFAIL\n' | tee -a "$R"; FAILED=1; }
EX=$OUT/ex/examples; P=$OUT/ex/production

echo "== checks"
mkdir -p "$OUT/empty"
check runjetscape_unprepared stop "$OUT/empty" runJetscape "$EX/pythonic/oo_workflow.xml"
sed -E 's#<nEvents>[^<]*</nEvents>#<nEvents> 1 </nEvents>#' "$EX/pythonic/oo_workflow.xml" \
  > "$OUT/oo_workflow_1.xml"
check xscape_run_oo_workflow 0 "$OUT" glacier-run -w "$OUT/runs/oo_workflow" -u "$OUT/oo_workflow_1.xml"
grep_log xscape_run_oo_workflow "iSS"

echo "== X-SCAPE test XMLs ($TREE/config)"
# the test XMLs this wheel runs; every other one stops at a check (module, input, tag,
# LHAPDF6, automatic module setup off)
RUNS=" brick_hybrid_hadronization DIS MUSIC OO_ISR_MatterLBT_iColored photoproduction twostagehydro AuAu_2stage_MUSIC2_hadrons FSFileTest jetscape_user "
mkdir -p "$OUT/xml"
for x in $(cd "$TREE/config" && find . -name '*.xml' ! -name jetscape_main.xml ! -name 'HH_*' | sed 's#^\./##' | sort); do
  n=$(echo "$x" | tr / _ | sed 's/\.xml$//')
  short=${n#jetscape_user_}
  sed -E 's#<nEvents>[^<]*</nEvents>#<nEvents>1</nEvents>#' "$TREE/config/$x" > "$OUT/xml/$n.xml"
  case "$RUNS" in *" $short "*) e=0 ;; *) e=stop ;; esac
  check "xml_$n" $e "$OUT" glacier-run -w "$OUT/runs/$n" -u "$OUT/xml/$n.xml"
done

echo "== examples (from $EX)"
O=$OUT/py
check oo_workflow_py 0 "$EX/pythonic" python oo_workflow.py --events 1 --outdir "$O/oo_workflow"
check run_prod 0 "$P/prod_hydro" python run_prod.py --events 1 --outdir "$O/run_prod" --seed-registry none
check run_prod_vacuum 0 "$P/prod_jet" python run_prod_vacuum.py --events 1 --outdir "$O/run_prod_vacuum" --seed-registry none
check run_prod_oo_isr 0 "$P/prod_isr" python run_prod_oo_isr.py --events 1 --outdir "$O/run_prod_oo_isr" --seed-registry none
check per_event_loop 0 "$EX" python per_event_loop.py --events 1 --outdir "$O/per_event_loop"
check bulk_h5_writer 0 "$EX" python python_bulk_h5_writer.py --events 1 --out "$O/bulk_h5/hydro_evo.h5" --no-plot
check inspect_bulk_info 0 "$EX" python inspect_bulk_info.py --events 1 --outdir "$O/inspect_bulk" --no-show
check bulk_root_writer 0 "$O" python "$EX/python_bulk_root_writer.py"
check pymod_from_xml 0 "$EX/python_modules" python run_from_xml.py --outdir "$O/pymod_xml"
check pymod_by_hand 0 "$EX/python_modules" python run_by_hand.py --outdir "$O/pymod_hand"
check pymod_pythonic 0 "$EX/python_modules" python run_by_hand_pythonic.py --style new --outdir "$O/pymod_py"
# multi_hard: the event's other hard scatterings
J=$P/prod_jet
check auau_extra_hard 0 "$J" python run_prod_jet.py --events 1 --seed 1 --extra-hard --hadrons-only \
  --outdir "$O/auau_extra" --seed-registry none
grep_log auau_extra_hard "extra scattering"
# 2+1D: TRENTo + free streaming (on the GPU) + MUSIC (USE_FREESTREAM, from 1.7 on)
check auau_2d_fs_gpu 0 "$J" python run_prod_jet_single.py --events 1 --seed 1 \
  --user-xml ../config/AuAu_SIMS_2d_AA22.xml --fs-gpu --outdir "$O/auau_2d" --seed-registry none
check nene_5360_extra_hard 0 "$J" python run_prod_jet.py --events 1 --seed 1 \
  --user-xml ../config/NeNe_5360_jet.xml --grid ../config/grid_oo.yaml --extra-hard --hadrons-only \
  --outdir "$O/nene" --out NeNe_5360_seed0001.h5 --seed-registry none
check oo_5360_mb_run_jobs 0 "$J" env TAG_PREFIX=OO_5360_seed ./run_jobs.sh --campaign smoke 1 1 1 "$O/oo_mb" \
  --user-xml ../config/OO_5360_jet.xml --grid ../config/grid_oo.yaml --hard none --extra-hard --hadrons-only
check jobmon 0 "$OUT" glacier-jobmon "$O/oo_mb" --njobs 1
check h5_inspect 0 "$OUT" bash -c "glacier-h5-inspect \$(ls '$O'/oo_mb/*_hadrons_bulk_jet.h5 | head -1)"
check check_deposition 0 "$OUT" glacier-check-deposition "$O/auau_extra"
# the campaign runner as a command (its driver: $PROD_SCRIPT, default the pair driver): the
# commands only, nothing written
check run_jobs_dry 0 "$OUT" glacier-run-jobs --dry-run 2 1 1 "$O/dry"
grep_log run_jobs_dry "seed 2 \\(to run\\): .*run_prod.py --events 1 --seed 2"
[ ! -e "$O/dry" ] || { printf 'run_jobs_dry: wrote files\t-\t-\t-\tFAIL\n' | tee -a "$R"; FAILED=1; }
# --driver, and one job from any folder (glacier-prod): the wheel's drivers, the driver's own --help
check run_jobs_driver 0 "$OUT" glacier-run-jobs --driver jet --dry-run 1 1 1 "$O/dry"
grep_log run_jobs_driver "run_prod_jet_single.py --events 1 --seed 1"
check prod_list 0 "$OUT" glacier-prod --list
grep_log prod_list "jet-wake +/.*/prod_jet/run_prod_jet.py"
check prod_help 0 "$OUT" glacier-prod jet --help
grep_log prod_help "usage: run_prod_jet_single.py"
# the event as HepMC3 for Rivet (pyhepmc), with the decay history and the beams
mkdir -p "$O/hepmc" "$O/hepmc_old"
check hepmc3 0 "$O" glacier-to-hepmc3 "$O/auau_extra" --out "$O/hepmc/auau_extra.hepmc"
# the old names until 2.0: the script at its old path, and the folder's old name (a link that
# glacier-examples makes in the copy)
check hepmc3_old_script 0 "$O" glacier-to-hepmc3 "$O/auau_extra" \
  --out "$O/hepmc_old/auau_extra.hepmc"
check hepmc3_graphs 0 "$O" bash -c "python -m pyglacier.hepmc3_check '$O'/hepmc/*.hepmc"
grep_log hepmc3_graphs " 0 problem"

echo "== glacier-analysis (the guide's step 6)"
GLACIER_ANALYSIS=${GLACIER_ANALYSIS:-${JS_ANALYSIS:-}}
if [ -n "$GLACIER_ANALYSIS" ]; then
  JSA=$(cd "$GLACIER_ANALYSIS" && pwd)
else
  JSA=$OUT/glacier-analysis
  # the manifest's test fixture glacier-analysis; an empty pin fails the check instead of
  # leaving the clone on its default branch
  JSA_PIN=$(python "$HERE/../../tools/glacier" pin glacier-analysis) || JSA_PIN=
  check jsa_clone 0 "$OUT" bash -c "test -n '$JSA_PIN' && git clone -q https://github.com/glacier-hic/glacier-analysis.git '$JSA' && git -C '$JSA' checkout -q '$JSA_PIN'"
fi
check jsa_check_env 0 "$JSA" python env/check_env.py
check first_event 0 "$JSA" python analysis/tutorials/first_event.py "$O/oo_workflow"
grep_log first_event "dN_ch/deta at \\|eta\\| < 0.5"
check wake_hadrons_help 0 "$JSA/analysis" python wake_hadrons.py --help
check bulk_obs 0 "$JSA/analysis/bulk" python bulk_obs.py "$O/oo_mb"

echo "== notebooks"
check nb_oo_workflow 0 "$EX/pythonic" jupyter nbconvert --to notebook --execute oo_workflow.ipynb \
  --output-dir "$O/nb" --ExecutePreprocessor.timeout=1200
if [ "${SMOKE_NET:-1}" = 1 ]; then
  check nb_oo_analysis 0 "$EX/pythonic" jupyter nbconvert --to notebook --execute oo_analysis.ipynb \
    --output-dir "$O/nb" --ExecutePreprocessor.timeout=1200
fi

echo
echo "== $(grep -c $'\tok$' "$R") ok, $(grep -c $'\tFAIL$' "$R") failed ($R)"
exit $FAILED
