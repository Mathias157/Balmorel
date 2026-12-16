#!/bin/sh
### General options
### -- specify queue --
#BSUB -q hpc
### -- set the job Name (overridden by the submit script) --
#BSUB -J backcast_ablation_rolling
### -- ask for number of cores (default: 1) --
#BSUB -n 10
### -- specify that the cores must be on the same host --
#BSUB -R "span[hosts=1]"
### -- specify that we need 10GB of memory per core/slot --
#BSUB -R "rusage[mem=10GB]"
### -- specify that we want the job to get killed if it exceeds 10 GB per core/slot --
#BSUB -M 10GB
### -- set walltime limit: hh:mm --
#BSUB -W 72:00
### -- send notification at completion --
#BSUB -N
### -- Specify the output and error file. %J is the job-id --
#BSUB -o ../logs/backcast_ablation_rolling_%J.out
#BSUB -e ../logs/backcast_ablation_rolling_%J.err

# One arm of an ablation: the full-year run and then the rolling run that
# imports its results, in one job. Don't submit this directly: the submit
# script (e.g. jobs/submit_backcast_hydrocurve_ablation.sh) makes the scenario
# folder and submits this from inside it. The run names come from the folder
# name, e.g. backcast_abl_hydrocurve_with_F2023 and ..._R2023.

# Load error handling and GAMS paths
source ../jobs/functions.sh

name=$(basename "$PWD")
year=$(grep -oE '^[0-9]{4}' data/Y.inc)

# solve <F|R> <T file> <balopt file> <expected number of solves>
solve() {
  cat "data/$2" >data/T.inc
  cat "model/$3" >model/balopt.opt
  cd model
  gams Balmorel threads=$LSB_DJOB_NUMPROC --USEOPTIONFILE=2 --SCNAME=APS --scenario_name="${name}_$1${year}" 2>&1 | tee "../gams_$1.log"
  cd ..

  # Status 5 is optimal with infeasibilities after unscaling, as in backcast_F2023
  optimal=$(grep -c 'LP status (1): optimal' "gams_$1.log" || true)
  unscaled=$(grep -c 'LP status (5): optimal' "gams_$1.log" || true)
  if [ $((optimal + unscaled)) -ne "$4" ]; then
    echo "NOT OPTIMAL: ${name}_$1${year} had $((optimal + unscaled)) optimal solutions, expected $4"
    exit 1
  fi
  echo "OPTIMAL: ${name}_$1${year} had $4 optimal solutions, ${unscaled} with unscaled infeasibilities (LP status 5)"
}

solve F T_full.inc balopt_full.opt 1
solve R T_roll.inc balopt_roll.opt 52
