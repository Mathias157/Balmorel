#!/bin/bash
# Ablation of the reservoir hydro technoeconomics: the current backcast with
# and without the Reservoir Steps and their Hydro Bid Curve (pybalmorel ADR
# 0020). Builds one scenario folder per arm from the same snapshot of
# backcast/data and submits both at once, so they run in parallel. Each job
# (jobs/backcast_ablation_rolling.sh) solves its own full-year run and then
# its own rolling run.
#
#   backcast_abl_hydrocurve_with     the current backcast: every area's
#                                    reservoir hydro in 10 equal steps, with
#                                    VOMs from the 2023 ENTSO-E bid curve
#   backcast_abl_hydrocurve_without  base's own hydro units and costs: one
#                                    block per continental area at VOM 0-1, and
#                                    the Nordic ten steps at GDATA's VOM 1-10
#
# Nothing else differs. Capacity, reservoir volume, level band, inflow and
# ratings are the same per area in both arms, so the difference between the
# runs is the effect of the steps and their costs alone.
#
# Usage, on the cluster, from anywhere in the repository:
#   jobs/submit_backcast_hydrocurve_ablation.sh [--no-submit]
# --no-submit only builds the folders. Existing folders are never overwritten:
# delete both to rebuild, so the two arms always share one snapshot.
set -eu

year=2023
seasons='S01*S52'
prefix=backcast_abl_hydrocurve

cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"

submit=1
if [ "${1:-}" = "--no-submit" ]; then
  submit=0
fi

for arm in with without; do
  if [ -e "${prefix}_${arm}" ]; then
    echo "${prefix}_${arm} exists: delete both arms' folders to rebuild them"
    exit 1
  fi
done

# The 'with' arm needs the overrides and the includes that load them
for symbol in GKFX GOMVCOSTO HYRSMAXVOL_G; do
  if ! [ -s "backcast/data/${symbol}_RESERVOIR.inc" ] ||
    ! grep -q "INCLUDE '../data/${symbol}_RESERVOIR.inc'" "backcast/data/${symbol}.inc"; then
    echo "backcast/data/${symbol}.inc doesn't load ${symbol}_RESERVOIR.inc: rerun the reservoir_hydro step"
    exit 1
  fi
done
# The 'without' arm falls back to base, which must not hold the split and the
# curve itself (as it did in Balmorel_data 67783d9)
if grep -qE '^ *FR_A *\. *GNR_RES_WTR_NOPMP_MC' base/data/GKFX.inc ||
  grep -q 'GNR_RES_WTR_NOPMP_MC' base/data/GOMVCOSTO.inc; then
  echo "base/data still has the hand-made hydro steps of 67783d9, so there is no 'without' to run."
  echo "Sync the reverted GKFX.inc, GOMVCOSTO.inc and HYRSMAXVOL_G.inc to base/data first."
  exit 1
fi

mkdir -p logs

for arm in with without; do
  dir="${prefix}_${arm}"
  mkdir -p "$dir/model" "$dir/simex"
  cp -r backcast/data "$dir/data"
  cp backcast/model/Balmorel.gms backcast/model/cplex.op2 \
    backcast/model/balopt_full.opt backcast/model/balopt_roll.opt "$dir/model/"
  printf 'SET Y(YYY) "Years in the simulation"\n/\n%s\n/;\n' "$year" >"$dir/data/Y.inc"
  printf 'SET S(SSS) "Seasons in the simulation"\n/\n%s\n/;\n' "$seasons" >"$dir/data/S.inc"
done

without="${prefix}_without/data"
for symbol in GKFX GOMVCOSTO; do
  echo "* Ablation: no Reservoir Steps or Hydro Bid Curve, base's own hydro units and costs" \
    >"$without/${symbol}_RESERVOIR.inc"
done
# Base's units need the same storage per MW as the steps they replace (equal
# across an area's steps), or the ablation would change the volumes too
cat >>"$without/HYRSMAXVOL_G.inc" <<'EOF'

* Ablation: base's own hydro units, with the Reservoir Steps' storage per MW,
* so that every area keeps the same reservoir volume
HYRSMAXVOL_G(AAA,'GNR_RES_WTR_NOPMP') = HYRSMAXVOL_G(AAA,'GNR_RES_WTR_NOPMP_MC-01');
HYRSMAXVOL_G(AAA,'GNR_RES_WTR_PMP_MC-01') = HYRSMAXVOL_G(AAA,'GNR_RES_WTR_NOPMP_MC-01');
EOF
echo "Built ${prefix}_with and ${prefix}_without"

if [ "$submit" -eq 1 ]; then
  for arm in with without; do
    (cd "${prefix}_${arm}" && bsub -J "${prefix}_${arm}" <../jobs/backcast_ablation_rolling.sh)
  done
fi
