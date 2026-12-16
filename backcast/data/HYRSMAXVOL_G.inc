* The backcast's reservoir volumes come from the reservoir_hydro step of
* backcast/weatheryear (pybalmorel ADR 0020), which appends its override below.
$include '../../base/data/HYRSMAXVOL_G.inc';

* Reservoir hydro of the weather year, by pybalmorel.weatheryear.reservoir_hydro (see pybalmorel ADR 0020)
$if EXIST '../data/HYRSMAXVOL_G_RESERVOIR.inc' $INCLUDE '../data/HYRSMAXVOL_G_RESERVOIR.inc';
