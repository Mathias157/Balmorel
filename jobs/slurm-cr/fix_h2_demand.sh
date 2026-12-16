#!/bin/bash
### General options
### -- specify partition and account --
#SBATCH --partition=fatnode
#SBATCH --account=dtu_00075
### -- set the job Name --
#SBATCH --job-name=GREAT_fix_h2_demand
### -- ask for number of cpus (default: 1) --
#SBATCH --cpus-per-task=4
### -- specify that the cpus must be on the same node --
#SBATCH --nodes=1
### -- memory: CR_CORE does not reserve it, only picks nodes with this much in total --
#SBATCH --mem=100G
### -- set walltime limit: D-HH:MM:SS --
#SBATCH --time=0-08:00:00
### -- send notification at completion --
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=mberos@dtu.dk
### -- Specify the output and error file. %j is the job-id --
#SBATCH --output=logs/GREAT_fix_h2_demand_%j.out
#SBATCH --error=logs/GREAT_fix_h2_demand_%j.err

# Adds the hydrogen used by biogas methanation to H2_DEMAND_YCR(ST) in the sweep's MainResults
# (GREAT docs/adr/0114), then rebuilds every pickle saved in analysis/files from all the results.
#
# Safe to submit again: files that are already corrected are skipped. Files that fit neither the
# corrected nor the uncorrected state are left alone and listed. The job then still rebuilds the
# pickles, but ends as FAILED so that the mail shows it. The originals stay in
# <scenario>/model/before_h2_fix/ (about 41 GB for the sweep) until deleted by hand.
#
# Don't run it while Balmorel jobs are writing results: the pickles would hold half of them.
#
# Usage, from scripts/Balmorel/:
#   sbatch jobs/slurm-cr/fix_h2_demand.sh
#   sbatch --export=ALL,REPORT_ONLY=yes jobs/slurm-cr/fix_h2_demand.sh   # changes nothing

cd "${SLURM_SUBMIT_DIR:-$PWD}"
if [ ! -d jobs/slurm-cr ]; then
    echo "ERROR: run from scripts/Balmorel/, not $PWD"
    exit 1
fi

# gamsapi needs GAMS 53.5: with .env's 46.5 it reads the wrong symbols, see ccs_storage_all.sh
VERIFY_GAMS_DIR="${VERIFY_GAMS_DIR:-/home/projects/dtu_00075/apps/gams/gams53.5_linux_x64_64_sfx}"
if [ ! -x "$VERIFY_GAMS_DIR/gams" ] || [ ! -x "$VERIFY_GAMS_DIR/gdxdiff" ]; then
    echo "ERROR: no gams or gdxdiff in VERIFY_GAMS_DIR=$VERIFY_GAMS_DIR"
    exit 1
fi
export GAMS_SYSTEM_DIR_OVERRIDE="$VERIFY_GAMS_DIR"
export GAMS_SYSTEM_DIR="$VERIFY_GAMS_DIR"
export PATH="$VERIFY_GAMS_DIR:$PATH"
export LD_LIBRARY_PATH="$VERIFY_GAMS_DIR:${LD_LIBRARY_PATH:-}"
export PYTHONUNBUFFERED=1

if [ "${REPORT_ONLY:-no}" = yes ]; then
    pixi run fix-h2-demand
    exit $?
fi

echo "=== Correcting the result files at $(date)"
pixi run fix-h2-demand --apply
fix_status=$?

echo
echo "=== Rebuilding the pickles at $(date)"
pixi run analyse rebuild-pickles
rebuild_status=$?

echo
echo "=== Done at $(date): fix-h2-demand exit $fix_status, rebuild-pickles exit $rebuild_status"
[ "$fix_status" -eq 0 ] && [ "$rebuild_status" -eq 0 ]
