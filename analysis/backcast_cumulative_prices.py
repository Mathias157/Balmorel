"""Prices of the cumulative backcast runs of R2023, against ENTSO-E.

Each run keeps everything the run before it had and adds one step (see
Cumulative backcast runs in CONTEXT.md), so the rows read top to bottom as
a path, and a step's effect is the change from the row above. ENTSO-E's
day-ahead prices are the reference. Panels:
- Price level: the mean price.
- Price shape: the standard deviation of hourly prices.
- Hourly error: the mean absolute difference from ENTSO-E in each hour.

All three are pooled over the region-hours that both sides have, the same
for every run, so the last run's level and shape are those of the Prices
slide (from pybalmorel's prices.csv). Balmorel's prices go through the same
pybalmorel steps as in `format`: zones mean-aggregated to comparison
regions, the Backcast Calendar, and €2016 to nominal €2023. Hourly
correlation is plotted elsewhere.

Only EL_PRICE_YCRST is read from each MainResults GDX, cached per run in
analysis/files/, so backcast/backcastoutput (one run's cache, used by the
other figures) is left alone.

Run from the repo root (GAMS_SYSTEM_DIR comes from .env):
    pixi run python analysis/backcast_cumulative_prices.py
"""

import os
import warnings
from pathlib import Path

import click
import gams.transfer as gt
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.transforms import blended_transform_factory, offset_copy
from pybalmorel.backcasting.__main__ import (
    aggregate_regions,
    balmorel_prices_in_year,
    format_balmorel_df,
    format_entsoe_data,
    join_hourly,
)
from pybalmorel.backcasting.plotstyle import BALMOREL_COLOUR, ENTSOE_COLOUR

from backcast_ablation_tornado import BASELINE, GRID, SURFACE, TEXT, TEXT_MUTED, save, set_font

# Run (MainResults_backcast_<run>_R<year>.gdx) -> slide label, steps added
RUNS = {
    "PA": ("Post-ablation ref", "PA"),
    "PABFHM": ("+ Coal grouping fix, hydro MC curves", "BF · HM"),
    "PABFHMTP": ("+ Transmission availability", "TP"),
    "PABFHMTPXM": ("+ Weekly flow cap", "XM"),
    "PABFHMTPXMGF": ("+ Capacity & reservoir fixes", "GF"),
}
SYMBOL = "EL_PRICE_YCRST"
EUROPE = "Europe (pooled)"
PANELS = {
    "mean": ("Price level", "mean"),
    "std": ("Price shape", "σ of hourly prices"),
    "mae": ("Hourly error", "mean |Balmorel − ENTSO-E|"),
}


# ------------------------------- #
#             Data                #
# ------------------------------- #


def read_prices(run: str, year: int, model_path: Path, cache_path: Path, overwrite: bool):
    """Balmorel's hourly price per comparison region (nominal € of `year`),
    columns 'Region', 'Time', 'Value'. The raw symbol is cached per run."""
    scenario = f"backcast_{run}_R{year}"
    cache = cache_path / f"{SYMBOL}_{scenario}.pkl"
    if cache.exists() and not overwrite:
        raw = pd.read_pickle(cache)
    else:
        print(f"Reading {SYMBOL} of {scenario}")
        container = gt.Container(system_directory=os.environ.get("GAMS_SYSTEM_DIR"))
        container.read(str(model_path / f"MainResults_{scenario}.gdx"), symbols=[SYMBOL])
        raw = container[SYMBOL].records
        raw.columns = ["Year", "Country", "Region", "Season", "Time", "Unit", "Value"]
        cache_path.mkdir(parents=True, exist_ok=True)
        raw.to_pickle(cache)

    # gams.transfer gives categoricals, which pybalmorel's region renaming can't extend
    raw = raw[raw.Year == str(year)][["Region", "Season", "Time", "Value"]]
    raw = raw.astype({"Region": str, "Season": str, "Time": str})
    prices = format_balmorel_df(aggregate_regions(raw, "mean", ["Season", "Time"]), year)
    return balmorel_prices_in_year(prices, year)


def read_entsoe_prices(entsoe_path: Path, year: int) -> pd.DataFrame:
    """ENTSO-E's hourly day-ahead price per comparison region, as `format` reads it."""
    zones = pd.concat(
        format_entsoe_data(pd.read_csv(f), "h", f, year, "day_ahead_prices")
        for f in sorted(entsoe_path.glob(f"{year}_*_day_ahead_prices.csv"))
    )
    return aggregate_regions(zones, "mean", ["Time"])


def metrics(df: pd.DataFrame) -> pd.Series:
    """Level, shape and hourly error of BALMOREL against ENTSOE, over all rows of `df`."""
    return pd.Series({
        "mean": df.BALMOREL.mean(),
        "std": df.BALMOREL.std(),
        "mae": (df.BALMOREL - df.ENTSOE).abs().mean(),
        "entsoe_mean": df.ENTSOE.mean(),
        "entsoe_std": df.ENTSOE.std(),
        "hours": len(df),
    })


# ------------------------------- #
#            Drawing              #
# ------------------------------- #


def fmt(v: float) -> str:
    return f"{v:.0f}" if abs(v) >= 10 else f"{v:.1f}"


def row_labels(ax, y: np.ndarray):
    """Each run's label, with the letters of its step in muted type under it."""
    trans = blended_transform_factory(ax.transAxes, ax.transData)
    for yi, (label, letters) in zip(y, RUNS.values()):
        ax.text(-0.06, yi, label, ha="right", va="bottom", fontsize=7, color=TEXT,
                transform=offset_copy(trans, fig=ax.figure, y=0.5, units="points"))
        ax.text(-0.06, yi, letters, ha="right", va="top", fontsize=5.5, color=TEXT_MUTED,
                transform=offset_copy(trans, fig=ax.figure, y=-1.5, units="points"))


def draw_panel(ax, panel: str, europe: pd.DataFrame, xlim: tuple[float, float]):
    title, desc = PANELS[panel]
    values = europe[panel].to_numpy()
    y = np.arange(len(values))[::-1]

    ax.set_xlim(*xlim)
    ax.set_ylim(-0.6, len(values) - 0.05)  # a header band for the ENTSO-E label
    ax.grid(axis="x", color=GRID, lw=0.5, zorder=0)
    ax.set_axisbelow(True)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.set_yticks([])
    ax.tick_params(axis="x", length=0, colors=TEXT_MUTED, labelsize=6.5)
    ax.xaxis.set_major_locator(plt.MaxNLocator(4, integer=True))
    ax.set_title(f"{title}  ·  €/MWh", loc="left", color=TEXT, fontsize=8,
                 fontweight="semibold", pad=11)
    ax.text(0, 1.015, desc, transform=ax.transAxes, color=TEXT_MUTED, fontsize=6, va="bottom")

    if panel == "mae":
        ref = 0.0
        ax.axvline(0, color=BASELINE, lw=0.8, zorder=2)
    else:
        ref = europe[f"entsoe_{panel}"].iloc[0]
        ax.axvline(ref, color=ENTSOE_COLOUR, lw=1.2, ls=(0, (3, 2)), zorder=2)
        ax.annotate(f"ENTSO-E {fmt(ref)}", (ref, len(values) - 0.3), xytext=(3, 0),
                    textcoords="offset points", ha="left", va="center", fontsize=6,
                    color=TEXT_MUTED, zorder=4)

    # The path through the runs, then the dots on top of it
    ax.plot(values, y, color=BALMOREL_COLOUR, lw=1.0, alpha=0.5, zorder=3)
    ax.plot(values, y, ls="none", marker="o", ms=5, color=BALMOREL_COLOUR,
            mec=SURFACE, mew=1.0, zorder=4)
    # Each value on the side of its dot away from the ENTSO-E line
    for v, yi in zip(values, y):
        right = v >= ref
        ax.annotate(fmt(v), (v, yi), xytext=(5 if right else -5, 0),
                    textcoords="offset points", ha="left" if right else "right",
                    va="center", fontsize=6.5, color=TEXT, zorder=5)


def panel_xlim(values: list[float], lo: float | None = None, pad: float = 0.22):
    """A range around `values`, with room on both sides for the value labels."""
    v_lo, v_hi = min(values), max(values)
    span = max(v_hi - v_lo, 1.0)
    return (v_lo - pad * span if lo is None else lo), v_hi + pad * span


@click.command()
@click.option("--year", default=2023, show_default=True)
@click.option("--overwrite", is_flag=True, help="Reread the MainResults GDXs")
@click.option("--model-path", default="backcast/model", show_default=True)
@click.option("--entsoe-path", default="backcast/entsoedata", show_default=True)
@click.option("--cache-path", default="analysis/files", show_default=True)
@click.option("--plot-path", default="analysis/plots", show_default=True)
@click.option("--output-path", default="analysis/output", show_default=True)
def main(year, overwrite, model_path, entsoe_path, cache_path, plot_path, output_path):
    model_path, cache_path = Path(model_path), Path(cache_path)
    plot_path, output_path = Path(plot_path), Path(output_path)
    set_font()

    entsoe = read_entsoe_prices(Path(entsoe_path), year)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # join_hourly's per-region coverage
        joined = {
            run: join_hourly(entsoe, read_prices(run, year, model_path, cache_path, overwrite),
                             year, "price")
            for run in RUNS
        }

    # The same region-hours for every run
    common = joined[next(iter(RUNS))].index
    for df in joined.values():
        common = common.intersection(df.index)
    joined = {run: df.loc[common] for run, df in joined.items()}
    regions = common.get_level_values("Region").unique()
    print(f"{len(common)} region-hours in {len(regions)} regions, in every run")

    table = pd.concat(
        pd.concat([
            df.groupby(level="Region").apply(metrics),
            metrics(df).to_frame(EUROPE).T,
        ]).rename_axis("region").reset_index().assign(run=run, label=RUNS[run][0])
        for run, df in joined.items()
    )[["run", "label", "region", "mean", "std", "mae", "entsoe_mean", "entsoe_std", "hours"]]
    output_path.mkdir(parents=True, exist_ok=True)
    out_csv = output_path / f"backcast_cumulative_prices_R{year}.csv"
    table.round(2).astype({"hours": int}).to_csv(out_csv, index=False)
    print("wrote", out_csv)

    europe = table[table.region == EUROPE].set_index("run")
    print(europe[["mean", "std", "mae", "entsoe_mean", "entsoe_std"]].round(2).to_string())

    xlims = {
        "mean": panel_xlim([*europe["mean"], europe.entsoe_mean.iloc[0]]),
        "std": panel_xlim([*europe["std"], europe.entsoe_std.iloc[0]]),
        "mae": panel_xlim(list(europe["mae"]), lo=0, pad=0.15),
    }

    fig, axes = plt.subplots(1, 3, figsize=(6.0, 2.6), sharey=True)
    fig.subplots_adjust(left=0.29, right=0.97, top=0.76, bottom=0.17, wspace=0.2)
    for ax, panel in zip(axes, PANELS):
        draw_panel(ax, panel, europe, xlims[panel])
    row_labels(axes[0], np.arange(len(RUNS))[::-1])

    handles = [
        Line2D([], [], color=BALMOREL_COLOUR, marker="o", ms=4.5, mec=SURFACE, mew=0.8,
               lw=1.0, alpha=1.0, label="Balmorel run"),
        Line2D([], [], color=ENTSOE_COLOUR, lw=1.2, ls=(0, (3, 2)), label=f"ENTSO-E {year}"),
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.29, 0.9), ncol=2,
               frameon=False, fontsize=6.5, labelcolor=TEXT_MUTED, handlelength=1.8,
               columnspacing=1.5, handletextpad=0.5, borderaxespad=0)
    fig.text(
        0.5, 0.02,
        f"Balmorel R{year}, each row adding its step to the row above; ENTSO-E day-ahead "
        f"prices. Pooled over the {len(regions)} countries and the hours both have; "
        f"nominal €{year}.",
        ha="center", va="bottom", color=TEXT_MUTED, fontsize=5.5,
    )
    save(fig, plot_path / f"backcast_cumulative_prices_R{year}")
    plt.close(fig)


if __name__ == "__main__":
    main()
