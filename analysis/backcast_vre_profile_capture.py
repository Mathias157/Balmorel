"""Input-only test of the weather-year wind and solar profiles against ENTSO-E.

Balmorel's backcast capture rates are too high: Europe-wide onshore 96% against
ENTSO-E's 87% in backcast_R2023, and 94-97% against 72-81% in the Nordics (see
backcast_capture_prices.py). Do the CorRES weather-year hourly profiles cause
that, or do Balmorel's prices? This prices both the CorRES profile and
ENTSO-E's observed output at the SAME observed ENTSO-E day-ahead prices, so
Balmorel's prices and dispatch play no part. If the CorRES profile earns about
ENTSO-E's capture rate, its timing is not the problem.

Result for 2023 (2026-12-04), output-weighted over regions with at least
0.5 TWh: onshore 85.1% (CorRES) vs 87.0% (ENTSO-E), offshore 86.2 vs 88.4,
solar 82.8 vs 81.5, Nordic onshore 76.7 vs 78.4; hourly correlation 0.94-0.98
for onshore. The profiles explain none of the wind gap, so it lies in
Balmorel's prices.

Per region (Balmorel's DE4-* and LU as DE, FIN as FI) and kind (onshore,
offshore, solar), over the hours where ENTSO-E reports a price and the
technology's own series (gaps are left out, not counted as 0):
  - capture rate of ENTSO-E's output and of the CorRES profile, both at
    ENTSO-E prices, and of the CorRES profile moved one hour earlier;
  - hourly correlation of CorRES and ENTSO-E output, and the best lag in
    -3..+3 h;
  - CorRES's raw full-load hours, Balmorel's calibrated WNDFLH/SOLEFLH, and
    ENTSO-E's output over Balmorel's GKFX;
  - the peak of Balmorel's available output over its capacity, which exceeds
    1 where the calibrated full-load hours are above CorRES's own.

The CorRES profile of a region is Balmorel's available energy before
curtailment: per area, GKFX x FLH x WND_VAR_T / sum(WND_VAR_T), summed over
the region's areas (resource grades included). Both sources are weighted the
same way across regions (ENTSO-E's TWh), so only the timing within each
region differs. ENTSO-E books the small offshore farms in SE4, FI and IE as
onshore, so there CorRES's onshore and offshore are compared with ENTSO-E's
onshore. Areas are onshore or offshore by name (_ONS/_OFF).

The profiles, capacities and full-load hours are read from
<scenario-path>/model/backcast_input_data.gdx, i.e. after the GAMS
assignments in data/*.inc. Rebuild that GDX (any pybalmorel backcasting
command with --reload-input) after changing GKFX.inc or the FLH files.
Prices come from the formatted backcastoutput/prices.csv (ENTSOE column),
generation from the raw ENTSO-E downloads. The Balmorel model capture rate is
added for context from backcast_capture_prices.py's output, if it exists.

Run from the repo root:
    pixi run python analysis/backcast_vre_profile_capture.py
"""

import shutil
import warnings
from pathlib import Path

import click
import gams.transfer as gt
import numpy as np
import pandas as pd
from pybalmorel.backcasting.__main__ import COMPARED_INSIDE, load_observed_generation
from pybalmorel.backcasting.calendar import backcast_calendar, backcast_hours
from pybalmorel.backcasting.flows import canonical_region

NORDIC = ["SE1", "SE2", "SE3", "SE4", "FI", "NO1", "NO2", "NO3", "NO4", "NO5", "DK1", "DK2"]
# ENTSO-E books these regions' small offshore wind as onshore
OFFSHORE_IN_ONSHORE = {"SE4", "FI", "IE"}
ENTSOE_SERIES = {"onshore": "Wind Onshore", "offshore": "Wind Offshore", "solar": "Solar"}
BALMOREL_TECHNOLOGIES = {"Onshore wind": "onshore", "Offshore wind": "offshore", "Solar PV": "solar"}


def region_of(balmorel_region: str) -> str:
    region = canonical_region(balmorel_region)
    return COMPARED_INSIDE.get(region, region)


def read_input_gdx(gdx: Path) -> gt.Container:
    with warnings.catch_warnings():  # the input GDX holds acronyms
        warnings.simplefilter("ignore")
        container = gt.Container(system_directory=str(Path(shutil.which("gams")).parent))
        container.read(str(gdx), symbols=["RRRAAA", "GKFX", "WNDFLH", "SOLEFLH",
                                          "WND_VAR_T", "SOLE_VAR_T"])
    return container


def area_table(container, year, flh_symbol, generator_pattern, area_region):
    """Capacity (MW) and calibrated FLH of each area with VRE capacity."""
    gkfx = container["GKFX"].records
    gkfx.columns = ["Y", "A", "G", "V"]
    gkfx = gkfx[gkfx.Y.astype(str) == str(year)].astype({"A": str, "G": str})
    flh = container[flh_symbol].records
    flh.columns = ["A", "FLH"]
    flh = flh.astype({"A": str}).set_index("A")
    capacity = (gkfx[gkfx.G.str.contains(generator_pattern) & gkfx.A.isin(flh.index)]
                .groupby("A").V.sum().rename("cap_MW"))
    table = flh.join(capacity, how="inner")
    table = table[table.cap_MW > 0]
    table["Region"] = table.index.map(area_region).map(region_of)
    return table


def profiles(container, symbol, areas, st_to_time, hours):
    records = container[symbol].records
    records.columns = ["A", "S", "T", "V"]
    records = records[records.A.astype(str).isin(areas)].astype({"A": str, "S": str, "T": str})
    records["Time"] = [st_to_time[(s, t)] for s, t in zip(records["S"], records["T"])]
    return (records.pivot_table(index="Time", columns="A", values="V", aggfunc="sum")
            .reindex(hours, fill_value=0).fillna(0))


def corres_by_region(container, year, hours):
    """Balmorel's available output per (region, kind), MWh per hour, and per-region metadata."""
    rrraaa = container["RRRAAA"].records.iloc[:, :2].astype(str)
    area_region = dict(zip(rrraaa.iloc[:, 1], rrraaa.iloc[:, 0]))
    calendar = backcast_calendar(year)
    st_to_time = dict(zip(zip(calendar.Season, calendar.Term), calendar.Timestamp))

    wind = area_table(container, year, "WNDFLH", "WIND", area_region)
    wind["kind"] = np.where(wind.index.str.contains("_OFF"), "offshore", "onshore")
    solar = area_table(container, year, "SOLEFLH", "PV", area_region)
    solar["kind"] = "solar"
    areas = pd.concat([wind, solar])
    areas.loc[areas.Region.isin(OFFSHORE_IN_ONSHORE) & (areas.kind == "offshore"), "kind"] = "onshore"

    profile = pd.concat([profiles(container, "WND_VAR_T", wind.index, st_to_time, hours),
                         profiles(container, "SOLE_VAR_T", solar.index, st_to_time, hours)], axis=1)
    empty = [a for a in areas.index if a not in profile or profile[a].sum() == 0]
    if empty:
        click.echo(f"Areas with capacity but no profile, left out: {empty}")
        areas = areas.drop(empty)
    profile = profile[areas.index]
    areas["raw_FLH"] = profile.sum()  # CorRES capacity factor summed over the calendar
    available = profile / profile.sum() * (areas.cap_MW * areas.FLH)

    output = {key: available[group.index].sum(axis=1)
              for key, group in areas.groupby(["Region", "kind"])}
    meta = areas.groupby(["Region", "kind"]).apply(lambda g: pd.Series({
        "cap_GW": g.cap_MW.sum() / 1e3,
        "balmorel_FLH": (g.cap_MW * g.FLH).sum() / g.cap_MW.sum(),
        "corres_raw_FLH": (g.cap_MW * g.raw_FLH).sum() / g.cap_MW.sum(),
        "n_areas": len(g),
    }))
    return output, meta


def compare(corres, meta, generation, prices, hours):
    rows, notes = [], []
    for (region, kind), available in sorted(corres.items()):
        series = ENTSOE_SERIES[kind]
        if region not in prices:
            notes.append(f"{region} {kind}: no ENTSO-E price")
            continue
        if region not in generation or series not in generation[region]:
            notes.append(f"{region} {kind}: no ENTSO-E {series}")
            continue
        observed = generation[region][series].reindex(hours)
        price = prices[region]
        ok = price.notna() & observed.notna()
        if not ok.any() or observed[ok].sum() <= 0:
            notes.append(f"{region} {kind}: ENTSO-E {series} empty")
            continue
        lags = {lag: observed[ok].corr(available.shift(lag)[ok]) for lag in range(-3, 4)}
        best_lag = max(lags, key=lambda lag: lags[lag])
        earlier = available.shift(-1).fillna(0)[ok]
        g, p, a = observed[ok], price[ok], available[ok]
        baseload = p.mean()
        entsoe_twh = g.mean() * len(hours) / 1e6
        info = meta.loc[(region, kind)]
        rows.append({
            "Region": region, "kind": kind, "hours": int(ok.sum()),
            "baseload": baseload,
            "ENTSOE_capture_price": (g * p).sum() / g.sum(),
            "CORRES_capture_price": (a * p).sum() / a.sum(),
            "CORRES_capture_price_shift_m1": (earlier * p).sum() / earlier.sum(),
            "corr_hourly": np.corrcoef(g, a)[0, 1],
            "best_lag_h": best_lag, "corr_at_best_lag": lags[best_lag],
            "ENTSOE_TWh": entsoe_twh,
            "BALMOREL_avail_TWh": a.mean() * len(hours) / 1e6,
            "cap_GW": info.cap_GW,
            "corres_raw_FLH": info.corres_raw_FLH,
            "balmorel_FLH": info.balmorel_FLH,
            "ENTSOE_implied_FLH": entsoe_twh * 1e3 / info.cap_GW,
            "peak_avail_over_cap": available.max() / (info.cap_GW * 1e3),
            "n_areas": int(info.n_areas),
        })
    table = pd.DataFrame(rows).set_index(["Region", "kind"])
    for source in ["ENTSOE", "CORRES"]:
        table[f"{source}_capture_rate"] = table[f"{source}_capture_price"] / table.baseload
    table["CORRES_capture_rate_shift_m1"] = table.CORRES_capture_price_shift_m1 / table.baseload
    table["gap_pp"] = 100 * (table.CORRES_capture_rate - table.ENTSOE_capture_rate)
    return table, notes


def summarise(table, label):
    """Output-weighted (ENTSO-E TWh) capture rates per kind."""
    rows = {}
    for kind, k in table.groupby(level="kind"):
        w = k.ENTSOE_TWh
        baseload = (w * k.baseload).sum() / w.sum()
        rows[(label, kind)] = {
            "regions": len(k),
            "ENTSOE_TWh": w.sum(),
            "ENTSOE_capture_rate": (w * k.ENTSOE_capture_price).sum() / w.sum() / baseload,
            "CORRES_capture_rate": (w * k.CORRES_capture_price).sum() / w.sum() / baseload,
            "CORRES_capture_rate_shift_m1":
                (w * k.CORRES_capture_price_shift_m1).sum() / w.sum() / baseload,
            "corr_hourly": (w * k.corr_hourly).sum() / w.sum(),
            "BALMOREL_model_capture_rate": (w * k.BALMOREL_model_capture_rate).sum() / w.sum()
            if k.BALMOREL_model_capture_rate.notna().all() else np.nan,
        }
    summary = pd.DataFrame.from_dict(rows, orient="index")
    summary.index.names = ["Region", "kind"]
    summary["gap_pp"] = 100 * (summary.CORRES_capture_rate - summary.ENTSOE_capture_rate)
    return summary


@click.command()
@click.option("--scenario-path", default="backcast", show_default=True)
@click.option("--entsoe-path", default="backcast/entsoedata", show_default=True)
@click.option("--year", default=2023, show_default=True)
@click.option("--min-twh", default=0.5, show_default=True,
              help="Regions and kinds with less ENTSO-E output are left out of the summary.")
@click.option("--model-capture", default="analysis/output/capture_prices_backcast_R2023.csv",
              show_default=True,
              help="backcast_capture_prices.py output, for the Balmorel model capture rate (context only).")
@click.option("--output-path", default="analysis/output", show_default=True)
def main(scenario_path, entsoe_path, year, min_twh, model_capture, output_path):
    scenario_path, output_path = Path(scenario_path), Path(output_path)
    hours = backcast_hours(year)

    container = read_input_gdx(scenario_path / "model/backcast_input_data.gdx")
    corres, meta = corres_by_region(container, year, hours)

    prices = pd.read_csv(scenario_path / "backcastoutput/prices.csv",
                         usecols=["Region", "Time", "ENTSOE"])
    prices["Time"] = pd.to_datetime(prices.Time, utc=True)
    prices = prices.pivot_table(index="Time", columns="Region", values="ENTSOE").reindex(hours)
    generation = load_observed_generation(entsoe_path, year)

    table, notes = compare(corres, meta, generation, prices, hours)

    table["BALMOREL_model_capture_rate"] = np.nan
    if Path(model_capture).exists():
        model = pd.read_csv(model_capture)
        model["kind"] = model.Technology.map(BALMOREL_TECHNOLOGIES)
        model = model.dropna(subset=["kind"]).set_index(["Region", "kind"])
        table["BALMOREL_model_capture_rate"] = model.BALMOREL_capture_rate.reindex(table.index)
    else:
        notes.append(f"{model_capture} not found: no Balmorel model capture rate")

    compared = table[table.ENTSOE_TWh >= min_twh]
    nordic = compared.index.get_level_values("Region").isin(NORDIC)
    summary = pd.concat([summarise(compared, "Europe"),
                         summarise(compared[nordic], "Nordic"),
                         summarise(compared[~nordic], "non-Nordic")])

    output_path.mkdir(parents=True, exist_ok=True)
    table.round(4).to_csv(output_path / f"vre_profile_capture_by_region_{year}.csv")
    summary.round(4).to_csv(output_path / f"vre_profile_capture_summary_{year}.csv")

    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 300)
    shown = ["hours", "ENTSOE_TWh", "ENTSOE_capture_rate", "CORRES_capture_rate", "gap_pp",
             "BALMOREL_model_capture_rate", "corr_hourly", "best_lag_h", "corres_raw_FLH",
             "balmorel_FLH", "ENTSOE_implied_FLH", "peak_avail_over_cap"]
    click.echo(table[shown].round(3).to_string())
    click.echo("\n" + summary.round(3).to_string())
    if notes:
        click.echo("\nNotes:\n  " + "\n  ".join(notes))
    click.echo(f"\nWrote vre_profile_capture_{{by_region,summary}}_{year}.csv to {output_path}")


if __name__ == "__main__":
    main()
