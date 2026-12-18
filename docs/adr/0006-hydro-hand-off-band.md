---
status: accepted
---

# 6. A rolling run may end a week slightly below the full-year run's reservoir level

The rolling backcast run (R) takes each week's reservoir levels from the full-year run (F) through `QWATERVOLINI` (`import_results`, `HYRSBB123 cont`). That equation is an equality, so R must release exactly the water F planned for the week. F plans with 24 sampled hours per week and R solves all 168, so the two see slightly different weeks. In NO3, week S46, R's week has about 1 GWh less wind than F's sample suggested. Imports were already at their weekly flow caps and exports were 0, so the only way left to cover that 1 GWh was to swap electric heating for backup heat. That set the price at about 2000 €2016/MWh for all 168 hours. It happened in `PABFHMTPXM_R2023`, `PABFHMTPXMGF_1_R2023`, `PABFHMTPXMGF_2_R2023` and the hydro-curve ablation with the curve. It came back after GF fixed it because the netted demand profile corrected NO3's autumn load towards ENTSO-E (S46 gap −43 → −13 GWh), which used up the spare capacity GF's wind fix had created.

We decided to let R end each week up to a small, bounded amount below F's level. `QWATERVOLINI` gains a positive variable `VHYRS_SLDN`, bounded by `HYRSBB123BAND_HOURS` hours of the area's full reservoir output (default 2) and costing `HYRSBB123BAND_COST` per MWh (default 10 €2016/MWh, scaled like hourly costs so it compares with prices). The switch is `HYRSBB123BAND yes` in a scenario's `balopt.opt`; the backcast's R options turn it on, base leaves it off.

## Consequences

- R never holds more than the band below F's level at any week boundary, because the rolling loop carries R's own end level into the next week (`VHYRS_S.FX` after each solve). Across Europe the band is 2 h × 103 GW ≈ 0.2 TWh, against 163 TWh of reservoir volume. NO3's band is 5.6 GWh, against the 1 GWh shortfall.
- The year's water is unchanged. The last week still ends at F's level for the start of the year (the season set wraps round, and that level stays fixed), so any shortfall is made up by then. R can never end a week above F's level; surplus water was already spilled (`QHYRSSEQ` is `≥`).
- In a week that uses the band, the price where reservoir hydro sets it is about the next week's water value plus the cost, instead of the backup heat's price.
- The band can be used at every week boundary, so the water moved by one week over the year is not bounded by the band alone. The cost keeps it to weeks where the next week's water is cheaper by more than 10 €2016/MWh. Check the total use after each run.
- `VHYRS_SLDN` is not in MainResults. Its levels are in `all_endofmodel.gdx`.
- So far it has only been compiled with the backcast data, not solved.

## Considered Options

- **Penalised slack on the weekly flow cap (`XFLOWCAP`):** rejected. The caps bind in 3063 of 8152 capped direction-weeks, so a slack would be used widely, and the cap is a calibration input taken from observed flows by exception (pybalmorel ADR 0017).
- **Penalised slack on `QWATERVOLINI` without a bound:** rejected. Its volume would only be limited by the penalty, so there would be no guarantee against moving TWh of water away from F's trajectory.
- **Extra water that does not carry over (reset to F's level after each week):** rejected. It creates water, so the year's hydro energy would no longer match F's.
- **A band in both directions:** not needed. R can already spill surplus water.
- **Make F's sampled hours reproduce each week's energy (wind, solar, demand, inflow):** not chosen now. It removes the cause rather than the symptom, but it changes how the inputs are prepared for F and does not cover the parts that are not inputs, such as electric heating.
- **Revert the netted demand profile:** rejected. It moved NO3's load towards ENTSO-E; the spike comes from the hard hand-off, and any week with no spare capacity can trigger it.
