#!/bin/sh
### General options
### -- specify queue --
#BSUB -q hpc
### -- set the job Name --
#BSUB -J backcasting_rolling
### -- ask for number of cores (default: 1) --
#BSUB -n 10
### -- specify that the cores must be on the same host --
#BSUB -R "span[hosts=1]"
### -- specify that we need 10GB of memory per core/slot --
#BSUB -R "rusage[mem=10GB]"
### -- specify that we want the job to get killed if it exceeds 5 GB per core/slot --
#BSUB -M 10GB
### -- set walltime limit: hh:mm --
#BSUB -W 72:00
### -- set the email address --
# please uncomment the following line and put in your e-mail address,
# if you want to receive e-mail notifications on a non-default address
##BSUB -u
### -- send notification at start --
##BSUB -B
### -- send notification at completion --
#BSUB -N
### -- Specify the output and error file. %J is the job-id --
### -- -o and -e mean append, -oo and -eo mean overwrite --
#BSUB -o ../logs/backcasting_rolling_%J.out
#BSUB -e ../logs/backcasting_rolling_%J.err

# Load error handling and GAMS paths
source ../jobs/functions.sh
source run_name.sh

# The year comes from data/Y.inc, written by backcast_fullyear.sh, whose
# results this run imports
year=$(grep -oE '^[0-9]{4}' data/Y.inc)
if [ "$(echo "$year" | wc -l)" -ne 1 ] || [ -z "$year" ]; then
  echo "data/Y.inc must contain exactly one year, found: '$year'"
  exit 1
fi

scenario='APS'
run_name='backcast'

# Rolling horison simulation
cat data/T_roll.inc >data/T.inc
cd model
cat balopt_roll.opt >balopt.opt
gams Balmorel threads=$LSB_DJOB_NUMPROC --USEOPTIONFILE=2 --SCNAME=$scenario --scenario_name="${run_name}_R${year}"
cd ../

optimality_check $LSB_JOBID 52
