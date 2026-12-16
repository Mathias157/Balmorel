"""Generate the 2023 weather-year .inc files for the backcast (no investment files).

Run from backcast/weatheryear:
    pixi run python run_weatheryear.py [YEAR]
    pixi run python run_weatheryear.py [YEAR] --hydro-profiles-only

--hydro-profiles-only skips WEATHERYEAR and rewrites only WTRRSVAR_S.inc and
WTRRRVAR_T.inc from the CapDev output already in output/, with their Hydro
Inflow Fallback (nearest region's profile). The other files keep later
steps' changes (demand-profile rewrites DE_VAR_T.inc, vre-flh the FLH).

The reservoir_hydro step writes its *_RESERVOIR.inc overrides straight into
../data, and its tables to output/<year>/reservoir_hydro; plot them with
    pixi run python -m pybalmorel.weatheryear.reservoir_hydro_plot 2023 --entsoe-path ../entsoedata [-r NO2]
"""
import sys

from pybalmorel.weatheryear.scenario_data import write_scenario_data

HYDRO_PROFILES = ("WTRRSVAR_S.inc", "WTRRRVAR_T.inc")

args = [a for a in sys.argv[1:] if not a.startswith("--")]
hydro_profiles_only = "--hydro-profiles-only" in sys.argv
year = int(args[0]) if args else 2023

if not hydro_profiles_only:
    from pybalmorel import WEATHERYEAR

    wy = WEATHERYEAR(year=year, config_fn="weatheryear_2023.yml", output_folder="output/")
    wy.get_vre_data()
    wy.get_demand_data()
    wy.get_hydro_data()
    wy.get_cop_data()
    wy.get_reservoir_hydro()

# Write the actual-weather (raw) output into the backcast's data/ folder,
# overwriting the files it writes there
written = write_scenario_data(
    capdev_dir=f"output/{year}/to_balmorel/CapDev/raw",
    to_balmorel_dir=f"output/{year}/to_balmorel",
    dest_dir="../data",
    only=HYDRO_PROFILES if hydro_profiles_only else None,
)
print(f"Wrote {len(written)} files to backcast/data: {', '.join(p.name for p in written)}")
