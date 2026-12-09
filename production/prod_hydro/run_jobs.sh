#!/usr/bin/env bash
# production/prod_hydro/run_jobs.sh
#
# Run N hydro production jobs (run_prod.py), one seed and one .h5 file per job, P at a time.
# This is ../common/run_jobs.sh driving run_prod.py; the options, the skip-completed-jobs
# restart and Ctrl-C handling are described there.
#
#   ./run_jobs.sh [-j P] [--mps] [--stagger S] [--campaign NAME] NJOBS EVENTS_PER_JOB FIRST_SEED [OUTDIR] [run_prod.py args...]
#   ./run_jobs.sh 20 25 0                         # unique seeds -> ./out/AuAu_0_10_<start time>_00NN.h5
#   ./run_jobs.sh 20 25 0 --campaign mb_a         # the same, named ./out/AuAu_0_10_mb_a_00NN.h5
#   ./run_jobs.sh 20 25 1                         # seeds 1..20 -> ./out/AuAu_0_10_seed00NN.h5
#   ./run_jobs.sh -j 4 --mps 20 25 0              # four at a time, sharing the GPU via CUDA MPS
#   ./run_jobs.sh 20 25 0 out_eta2p5 --grid ../config/grid_x10_eta2p5.yaml
#
# As before 1.1.0 the caller may set PROD_SCRIPT, TAG_PREFIX and PROD_OUTDIR (a driver of
# another folder, e.g. PROD_SCRIPT=$PWD/run_prod_jet_single.py TAG_PREFIX=bulk_seed); this
# folder's are the defaults.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PROD_SCRIPT="${PROD_SCRIPT:-$HERE/run_prod.py}"
export TAG_PREFIX="${TAG_PREFIX:-}"   # the caller's; empty: from the --user-xml's system (AuAu_0_10_seed, ...)
export PROD_OUTDIR="${PROD_OUTDIR:-$HERE/out}"
exec "$HERE/../common/run_jobs.sh" "$@"
