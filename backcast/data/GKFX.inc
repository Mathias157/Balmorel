* Backcast: the base capacities, plus nuclear units that ran in 2023 but are
* missing from base's 2023 column (see README.md, Capacity corrections). Their
* weekly GKRATE_ENTSOE ratings carry their outages and closures.
$include '../../base/data/GKFX.inc';

* Germany: Isar 2 and Neckarwestheim 2 (DE4-S) and Emsland (DE4-W) ran until
* 15 April 2023. Base has them in 2022 and at 0 from 2023.
GKFX('2023','DE4-S_A','GNR_ST_NUCL_CND_E-33') = GKFX('2022','DE4-S_A','GNR_ST_NUCL_CND_E-33');
GKFX('2023','DE4-W_A','GNR_ST_NUCL_CND_E-33') = GKFX('2022','DE4-W_A','GNR_ST_NUCL_CND_E-33');

* Finland: Olkiluoto 3 ran through 2023 (commercial operation from 16 April,
* test production before). Base adds it only from 2024.
GKFX('2023','FinA','GNR_ST_NUCL_CND_E-33') = GKFX('2024','FinA','GNR_ST_NUCL_CND_E-33');

* Switzerland: base GKFX_renewable.inc has CH's PV in GW where Balmorel reads MW
* (2017-2023: 1.91 ... 5.84, Switzerland's installed GW), so 2023 had 5.84 MW
* against about 6 GW built. Scaled here for the backcast only; base unchanged.
GKFX('2023','CH_VRE-PV_Utility_scale_no_tracking_RG1','GNR_PV-Utility_scale_no_tracking_RG1_Existing')
  = 1000 * GKFX('2023','CH_VRE-PV_Utility_scale_no_tracking_RG1','GNR_PV-Utility_scale_no_tracking_RG1_Existing');

* Norway NO3: base GKFX_renewable.inc has 837.6 MW of onshore wind in 2023
* (93.1 + 372.3 + 372.3 over the three resource grades, flat since 2020),
* against ENTSO-E's installed 2120 MW (installed generation capacity, NO3,
* 2023). NO3 thereby had half its observed wind output (2.7 vs 5.6 TWh), which
* vre-flh couldn't scale (factor 2.08), and imported about 300 MW more than
* observed all year; with the weekly flow cap, that had nowhere to come from
* (NO3, S46). Scaled to ENTSO-E's total, keeping base's split over grades;
* base unchanged. vre-flh then calibrates the level.
GKFX('2023','NO3_ONS_Existing_RG1','GNR_WT_Wind_ONS_Existing_RG1') = 2120 / 837.598 * GKFX('2023','NO3_ONS_Existing_RG1','GNR_WT_Wind_ONS_Existing_RG1');
GKFX('2023','NO3_ONS_Existing_RG2','GNR_WT_Wind_ONS_Existing_RG2') = 2120 / 837.598 * GKFX('2023','NO3_ONS_Existing_RG2','GNR_WT_Wind_ONS_Existing_RG2');
GKFX('2023','NO3_ONS_Existing_RG3','GNR_WT_Wind_ONS_Existing_RG3') = 2120 / 837.598 * GKFX('2023','NO3_ONS_Existing_RG3','GNR_WT_Wind_ONS_Existing_RG3');
