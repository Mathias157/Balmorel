* Level bands fitted to the ENTSO-E observed filling of 2023 (16.1.D), see pybalmorel ADR 0018:
* the fitted regions get a flat band from their observed minimum to their observed
* maximum (the top keeps base's highest HYRSMAXVOL share; HYRSMAXVOL_G.inc scales the
* volume so that it reaches the maximum). It replaces base's band, seasonal or flat.
* Base's RELAX_HYDROSTORAGE rule (fewer than 26 seasons) runs before this and doesn't apply to them.
* Written by: pixi run python analysis/hydro_reservoir_volumes.py 2023 --no-download --fit-band BG,ME,PT,RO,SE4
$include '../../base/data/HYRSDATA.inc';

* BG: 0.661-0.950 of the volume, 1349-1938 GWh
HYRSDATA('BG_A','HYRSMINVOL',SSS) = 0.661030;
HYRSDATA('BG_A','HYRSMAXVOL',SSS) = 0.950000;
* ME: 0.437-0.950 of the volume, 233-505 GWh
HYRSDATA('ME_A','HYRSMINVOL',SSS) = 0.437451;
HYRSDATA('ME_A','HYRSMAXVOL',SSS) = 0.950000;
* PT: 0.762-0.950 of the volume, 2098-2616 GWh
HYRSDATA('PT_A','HYRSMINVOL',SSS) = 0.761964;
HYRSDATA('PT_A','HYRSMAXVOL',SSS) = 0.950000;
* RO: 0.738-0.950 of the volume, 2141-2755 GWh
HYRSDATA('RO_A','HYRSMINVOL',SSS) = 0.738287;
HYRSDATA('RO_A','HYRSMAXVOL',SSS) = 0.950000;
* SE4: 0.526-0.960 of the volume, 103-188 GWh
HYRSDATA('SE4A','HYRSMINVOL',SSS) = 0.525957;
HYRSDATA('SE4A','HYRSMAXVOL',SSS) = 0.960000;
