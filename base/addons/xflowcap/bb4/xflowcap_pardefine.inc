* The seasonal flow cap is scenario data (pybalmorel weekly-flow-cap writes it for a backcast); there is no base default.
* A line without a value in a season has no cap; eps closes the line for the season.
PARAMETER XFLOWCAP_S(IRRRE,IRRRI,SSS)   'Most electricity a line may transmit in a season, as a share of its capacity times the season length (share; eps for 0)' %semislash%
$if not EXIST '../data/XFLOWCAP_S.inc' $abort 'XFLOWCAP=yes needs ../data/XFLOWCAP_S.inc (pybalmorel weekly-flow-cap)'
$INCLUDE '../data/XFLOWCAP_S.inc';
%semislash%;
