"""Does the hydro bid curve improve the backcast? Both arms against ENTSO-E.

Compares the rolling runs of jobs/submit_backcast_hydrocurve_ablation.sh:
`with` has every area's reservoir hydro in 10 Reservoir Steps priced by the
2023 Hydro Bid Curve (the current backcast), `without` has base's own hydro
units and costs. Everything else is the same in both, so a difference between
the arms is the effect of the steps and their costs.

Per region and for Europe, on the hours both arms and ENTSO-E have:
- price: mean, std of hourly prices, hourly and monthly mean absolute error,
  hourly median absolute error (unlike the std and the means, not driven by a
  few scarcity hours), hourly correlation (nominal € of the backcast year);
- hydro (reservoir and run-of-river): hourly mean absolute error (GW), energy
  in the wrong week (TWh, the sum of the weekly differences' sizes), hourly
  correlation, and the within-week slope of price on hydro output
  (backcast_hydro_slope.py).

`improvement` is how much closer to ENTSO-E the run is with the curve than
without it, in the metric's own unit: positive means the curve helps.

The curve is estimated from 2023's own hourly prices and hydro output, within
weeks. The slope, and to a lesser degree the hourly metrics, are therefore
partly fitted (marked in-sample). The evidence that the curve improves the
model is in the metrics between weeks: price mean, monthly price error and
hydro energy in the wrong week.

Europe is pooled over region-hours for prices. For hydro it is the sum over
regions (errors), the mean (correlation) or the median (slope).

Run from the repo root (GAMS_SYSTEM_DIR comes from .env), after fetching both
MainResults:
    pixi run python analysis/backcast_hydrocurve_ablation.py
"""

from pathlib import Path

import click
import pandas as pd
from pybalmorel.backcasting.calendar import backcast_calendar

from backcast_hydro_slope import balmorel_data, entsoe_data, within_week

ARMS = ["with", "without"]
EUROPE = "Europe"
# Metric -> (unit, in-sample, how Europe is made from the regions; None = pooled)
METRICS = {
    "price_mean": ("€/MWh", False, None),
    "price_monthly_mae": ("€/MWh", False, None),
    "price_std": ("€/MWh", True, None),
    "price_mae": ("€/MWh", True, None),
    "price_median_ae": ("€/MWh", True, None),
    "price_corr": ("-", True, None),
    "hydro_weekly_misplaced": ("TWh", False, "sum"),
    "hydro_mae": ("GW", True, "sum"),
    "hydro_corr": ("-", True, "mean"),
    "slope": ("€/MWh per GW", True, "median"),
}


def long_format(arms: dict[str, pd.DataFrame], entsoe: pd.DataFrame) -> pd.DataFrame:
    """One row per (Region, Time) that ENTSO-E and both arms have, with a
    column per source."""
    sources = {"ENTSOE": entsoe, **arms}
    return pd.concat(
        {name: df.rename_axis(index="Time", columns="Region").stack() for name, df in sources.items()},
        axis=1, join="inner",
    ).dropna().reorder_levels(["Region", "Time"]).sort_index()


def price_metrics(df: pd.DataFrame, source: str) -> dict[str, float]:
    """Price metrics of `source` over all region-hours of `df`."""
    error = df[source] - df.ENTSOE
    region, time = df.index.get_level_values("Region"), df.index.get_level_values("Time")
    return {
        "price_mean": df[source].mean(),
        "price_std": df[source].std(),
        "price_mae": error.abs().mean(),
        "price_median_ae": error.abs().median(),
        "price_monthly_mae": error.groupby([region, time.month]).mean().abs().mean(),
        "price_corr": df[source].corr(df.ENTSOE),
    }


def hydro_metrics(df: pd.DataFrame, source: str, price: pd.Series, week: pd.Series) -> dict[str, float]:
    """Hydro metrics of `source` in one region; `df` and `price` (of the same
    source) are indexed by Time."""
    error = df[source] - df.ENTSOE
    return {
        "hydro_mae": error.abs().mean(),
        "hydro_weekly_misplaced": error.groupby(week.reindex(df.index)).sum().abs().sum() / 1e3,
        "hydro_corr": df[source].corr(df.ENTSOE),
        "slope": within_week(price.reindex(df.index), df[source], week.reindex(df.index))["slope"],
    }


def comparison(prices: pd.DataFrame, hydro: pd.DataFrame, year: int, min_std: float) -> pd.DataFrame:
    """Every metric per region and for Europe: ENTSO-E, both arms, improvement."""
    week = backcast_calendar(year).set_index("Timestamp").Season
    values = {}
    for source in ["ENTSOE", *ARMS]:
        for region, df in prices.groupby(level="Region"):
            values.update({(m, region, source): v for m, v in price_metrics(df, source).items()})
        values.update({(m, EUROPE, source): v for m, v in price_metrics(prices, source).items()})
        for region, df in hydro.groupby(level="Region"):
            if df.ENTSOE.std() < min_std or region not in prices.index.get_level_values("Region"):
                continue
            metrics = hydro_metrics(df.droplevel("Region"), source, prices.loc[region, source], week)
            values.update({(m, region, source): v for m, v in metrics.items()})

    table = pd.Series(values).unstack().rename_axis(["metric", "region"])
    europe = [
        table.loc[[metric]].groupby(level="metric").agg(how).assign(region=EUROPE).set_index("region", append=True)
        for metric, (_, _, how) in METRICS.items() if how
    ]
    table = pd.concat([table, *europe])[["ENTSOE", *ARMS]]
    distance = table[ARMS].sub(table.ENTSOE, axis=0).abs()
    table["improvement"] = distance["without"] - distance["with"]
    table.insert(0, "unit", table.index.get_level_values("metric").map(lambda m: METRICS[m][0]))
    table["in_sample"] = table.index.get_level_values("metric").map(lambda m: METRICS[m][1])
    return table.reindex(METRICS, level="metric")


@click.command()
@click.option("--prefix", default="backcast_abl_hydrocurve", show_default=True,
              help="Scenario folders <prefix>_with and <prefix>_without")
@click.option("--entsoe-path", default="backcast/entsoedata", show_default=True)
@click.option("--year", default=2023, show_default=True)
@click.option("--min-std", default=0.1, show_default=True,
              help="Std of ENTSO-E's hydro output (GW) a region needs for the hydro metrics")
@click.option("--overwrite", is_flag=True,
              help="Reread the MainResults GDXs instead of each folder's backcastoutput cache")
@click.option("--output-path", default="analysis/output", show_default=True)
def main(prefix, entsoe_path, year, min_std, overwrite, output_path):
    hydro, prices = {}, {}
    for arm in ARMS:
        folder = f"{prefix}_{arm}"
        hydro[arm], prices[arm] = balmorel_data(f"{folder}_R{year}", folder, year, overwrite)
    e_hydro, e_prices = entsoe_data(entsoe_path, year)
    table = comparison(long_format(prices, e_prices), long_format(hydro, e_hydro), year, min_std)

    output_path = Path(output_path)
    output_path.mkdir(parents=True, exist_ok=True)
    out_csv = output_path / f"{prefix}_R{year}.csv"
    table.round(3).to_csv(out_csv)

    regions = table.drop(index=EUROPE, level="region")
    europe = table.xs(EUROPE, level="region").copy()
    europe["regions_better"] = (regions.improvement.round(6) > 0).groupby(level="metric").sum()
    europe["regions"] = regions.improvement.groupby(level="metric").count()
    with pd.option_context("display.width", 250, "display.max_columns", None, "display.max_rows", None):
        print(f"\nEurope, R{year}. improvement > 0: closer to ENTSO-E with the bid curve")
        print(europe.round(2))
        print("\nImprovement per region:")
        print(regions.improvement.unstack("metric")[list(METRICS)].round(2))
    print("saved", out_csv)


if __name__ == "__main__":
    main()
