$if     EXIST '../data/FUELPRICE_%SCNAME%.inc' $INCLUDE         '../data/FUELPRICE_%SCNAME%.inc';
$if not EXIST '../data/FUELPRICE_%SCNAME%.inc' $INCLUDE '../../base/data/FUELPRICE_%SCNAME%.inc';

* Historical (S,T)-resolved prices of the Series Fuels (pybalmorel backcasting fuelprices)
$if EXIST '../data/FUELPRICE_SERIES.inc' $INCLUDE '../data/FUELPRICE_SERIES.inc';
