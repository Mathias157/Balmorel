
POSITIVE VARIABLE VHYRS_CURT(Y,AAA,G,S,T)          "Hydro reservoir curtailment (MWh)";

* Hydro band (HYRSBB123 cont and HYRSBB123BAND yes, docs/adr/0006): a season may end below the
* imported level VHYRS_SL by at most HYRSBB123BAND_HOURS hours of the area's full reservoir output,
* at HYRSBB123BAND_COST Money/MWh. Defaults below; a balopt.opt may set its own.
$ifi not %HYRSBB123%==cont      $goto label_no_hydro_band_declare
$ifi not %HYRSBB123BAND%==yes   $goto label_no_hydro_band_declare
$if not set HYRSBB123BAND_HOURS $setglobal HYRSBB123BAND_HOURS 2
$if not set HYRSBB123BAND_COST  $setglobal HYRSBB123BAND_COST 10
POSITIVE VARIABLE VHYRS_SLDN(Y,AAA,SSS)            "Hydro energy (volume) by which the start of a season lies below the imported level VHYRS_SL (MWh)";
$label label_no_hydro_band_declare