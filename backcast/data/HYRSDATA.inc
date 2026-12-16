* The backcast's Level Band of BG, ME, PT, RO and SE4 (ADR 0018) comes from the
* reservoir_hydro step of backcast/weatheryear (pybalmorel ADR 0020), which appends its override below.
$include '../../base/data/HYRSDATA.inc';

* Reservoir hydro of the weather year, by pybalmorel.weatheryear.reservoir_hydro (see pybalmorel ADR 0020)
$if EXIST '../data/HYRSDATA_RESERVOIR.inc' $INCLUDE '../data/HYRSDATA_RESERVOIR.inc';
