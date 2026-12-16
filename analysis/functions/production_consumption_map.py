"""
Production and Consumption Maps

Annual production and consumption of one commodity per Balmorel region, on two
maps side by side, for one scenario and year. Drawn by analyse.py's
production-consumption-map command (GREAT docs/adr/0111).

Production is PRO_YCRAGF without storage discharge. Consumption is the
commodity's annual demand symbol, which holds storage and network losses but
not storage charging. So storage is left out of both maps except for its
losses, and the two totals balance:

- electricity: EL_DEMAND_YCR. EV charging is net of V2G.
- heat: H_DEMAND_YCRA.
- hydrogen: H2_DEMAND_YCR. Results from before 2026-12-16 lack the hydrogen used
  by biogas methanation. Those are refused, see check_methanation_hydrogen.
- biomethane: F_CONS_YCRA, Fuel BIOMETHANE. Balmorel calls all renewable methane
  BIOMETHANE, although some of it is e-methane, made from hydrogen and captured
  CO2 (Technology BIOMETH-DAC). Natural gas is a separate fuel and isn't included.

The difference between the maps is each region's net export. For electricity
and hydrogen it follows from the modelled grids. Biomethane has no grid: it
balances at one international node, and the biogas potential is set per country
(GMAXF), so small electricity price differences decide which of a country's
regions produce it.

Created on 15.12.2026
@author: Mathias Berg Rosendal
         PostDoc at DTU Management (Energy Economics & Modelling)
"""
# ------------------------------- #
#        0. Script Settings       #
# ------------------------------- #

import re
from dataclasses import dataclass
from importlib import resources

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.cm import ScalarMappable
from matplotlib.colors import LinearSegmentedColormap, Normalize, to_hex, to_rgb
from matplotlib.patches import Patch
from matplotlib.patheffects import withStroke
from shapely.geometry import box


@dataclass(frozen=True)
class Commodity:
    demand_symbol: str
    title: str
    scale_label: str
    fuel: str | None = None  # the demand symbol's rows to keep, if it is a fuel symbol


COMMODITIES = {
    "electricity": Commodity("EL_DEMAND_YCR", "Electricity", "Electricity, incl. losses, excl. storage cycling"),
    "heat": Commodity("H_DEMAND_YCRA", "Heat", "Heat, incl. losses, excl. storage cycling"),
    "hydrogen": Commodity("H2_DEMAND_YCR", "Hydrogen", "Hydrogen, incl. losses, excl. storage cycling"),
    "biomethane": Commodity("F_CONS_YCRA", "Biomethane", "Biomethane incl. e-methane, excl. fossil gas", fuel="BIOMETHANE"),
}

# MWh H2 per MWh biomethane, all vintages (base/data/HYDROGEN_METHANATION_DH2.inc).
# Only used to recognise results that lack this hydrogen, never to add it.
METHANATION_H2 = 0.5169

LABEL_SHARE = 0.03  # of the map's total
MIN_PEAK = 1e-3  # TWh; a smaller peak is solver dust, drawn on a 0-1 scale
BALANCE_TOLERANCE = 0.01  # of production

EQUAL_AREA = 3035  # ETRS89-LAEA Europe
AROUND_EUROPE = box(-30, 20, 70, 80)  # lon/lat, wide: what EQUAL_AREA can project
FRAME = box(2.5e6, 1.35e6, 6.55e6, 5.5e6)  # metres: Portugal to Cyprus, Malta to North Cape
FIGSIZE = (11, 5.6)

# One hue, near zero closest to the page
RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
STYLES = {
    "light": {"cmap": LinearSegmentedColormap.from_list("sequential", RAMP),
              "ink": "#1a1a1a", "border": "white", "not_modelled": "#e3e3e3"},
    "dark": {"cmap": LinearSegmentedColormap.from_list("sequential_dark", RAMP[::-1]),
             "ink": "#ededed", "border": "#191919", "not_modelled": "#333333"},
}

# ------------------------------- #
#          1. Functions           #
# ------------------------------- #


def scenario_rows(df: pd.DataFrame, scenario: str, symbol: str) -> pd.DataFrame:
    rows = df[df["Scenario"] == scenario]
    if rows.empty:
        raise ValueError(
            f"{scenario} has no rows in the collected {symbol}. If its results are newer than the cache, "
            "collect the symbol again with --overwrite, where the final GDX files are"
        )
    return rows.assign(Year=rows["Year"].astype(int))


def select_year(production: pd.DataFrame, year: int | None) -> int:
    """`year`, or the scenario's only year if it isn't given."""
    years = [int(y) for y in sorted(production["Year"].unique())]
    if year is None and len(years) == 1:
        return years[0]
    if year not in years:
        raise ValueError(f"Choose one of the scenario's years with --year: {years}")
    return year


def balance_by_region(production: pd.DataFrame, demand: pd.DataFrame, commodity: str, year: int) -> pd.DataFrame:
    """TWh of `commodity` produced and consumed per region. Every region with
    any production or demand row is in the table, so a modelled region without
    the commodity is 0, not missing."""
    spec = COMMODITIES[commodity]
    production = production[production["Year"] == year]
    demand = demand[demand["Year"] == year]
    regions = sorted(set(production["Region"]) | set(demand["Region"]))

    if spec.fuel is not None:
        demand = demand[demand["Fuel"] == spec.fuel]
    storage = production["Technology"].str.endswith("-STORAGE")
    produced = production[(production["Commodity"] == commodity.upper()) & ~storage]

    def per_region(rows: pd.DataFrame) -> pd.Series:
        return rows.groupby("Region")["Value"].sum().reindex(regions, fill_value=0.0)

    return pd.DataFrame({"production": per_region(produced), "consumption": per_region(demand)})


def check_methanation_hydrogen(production: pd.DataFrame, table: pd.DataFrame, year: int) -> None:
    """Raises if hydrogen consumption lacks exactly what biogas methanation
    used, i.e. the result file is from before OUTPUT_SUMMARY.inc counted it."""
    methanation = (production["Technology"] == "BIOGASMETHANATION") & (production["Year"] == year)
    missing = production.loc[methanation, "Value"].sum() * METHANATION_H2
    gap = table["production"].sum() - table["consumption"].sum()
    if missing > MIN_PEAK and abs(gap - missing) < BALANCE_TOLERANCE * missing:
        raise ValueError(
            f"H2_DEMAND_YCR lacks the {missing:.1f} TWh of hydrogen used by biogas methanation. Correct the result "
            "files (in GREAT: pixi run fix-h2-demand --apply), then rebuild the pickle with rebuild-pickles"
        )


def balance_gap(table: pd.DataFrame) -> tuple[str, bool]:
    """(the totals as text, whether they differ by more than BALANCE_TOLERANCE)."""
    produced, consumed = table["production"].sum(), table["consumption"].sum()
    gap = produced - consumed
    text = f"Production {produced:.1f} TWh, consumption {consumed:.1f} TWh, difference {gap:+.1f} TWh"
    return text, abs(gap) > max(BALANCE_TOLERANCE * produced, MIN_PEAK)


def region_shapes() -> gpd.GeoDataFrame:
    """pybalmorel's Balmorel map in an equal-area projection, cut to FRAME."""
    path = resources.files("pybalmorel.geofiles") / "2024 BalmorelMap.geojson"
    shapes = gpd.read_file(str(path)).rename(columns={"id": "Region"})[["Region", "geometry"]]
    shapes["geometry"] = shapes.make_valid()
    return shapes.clip(AROUND_EUROPE).to_crs(EQUAL_AREA).clip(FRAME)


def largest_part(geometry):
    parts = getattr(geometry, "geoms", [geometry])
    return max(parts, key=lambda part: part.area)


def value_text(value: float) -> str:
    return f"{value:.0f}" if value >= 10 else f"{value:.1f}"


def ink_on(colour) -> str:
    r, g, b = to_rgb(colour)
    return "white" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.45 else STYLES["light"]["ink"]


# ------------------------------- #
#            2. Main              #
# ------------------------------- #


def plot_production_consumption_map(
    table: pd.DataFrame, commodity: str, scenario: str, year: int, vmax: float | None = None, style: str = "light"
):
    """(fig, axes) with `table` (from balance_by_region) on two maps that share
    one linear colour scale, from 0 to `vmax` or the largest regional value.
    Regions with at least LABEL_SHARE of a map's total print their value."""
    spec, look = COMMODITIES[commodity], STYLES[style]
    shapes = region_shapes()
    modelled = shapes[shapes["Region"].isin(table.index)].set_index("Region")
    others = shapes[~shapes["Region"].isin(table.index)]
    missing = sorted(set(table.index) - set(modelled.index))
    if missing:
        raise ValueError(f"No shape in pybalmorel's map for region(s) {missing}")

    peak = float(table.max().max())
    norm = Normalize(0, vmax or (peak if peak > MIN_PEAK else 1.0))
    cmap = look["cmap"]
    west, south, east, north = FRAME.bounds

    fig, axes = plt.subplots(1, 2, figsize=FIGSIZE, dpi=200, layout="constrained")
    for ax, column in zip(axes, ["production", "consumption"], strict=True):
        values = table[column]
        total = values.sum()
        others.plot(ax=ax, color=look["not_modelled"], edgecolor=look["border"], linewidth=0.4)
        modelled.plot(ax=ax, color=[to_hex(cmap(norm(values[r]))) for r in modelled.index],
                      edgecolor=look["border"], linewidth=0.5)
        for region, value in values[values >= max(LABEL_SHARE * total, MIN_PEAK)].items():
            fill = cmap(norm(value))
            spot = largest_part(modelled.geometry[region]).representative_point()
            ax.text(spot.x, spot.y, value_text(value), ha="center", va="center", fontsize=8, color=ink_on(fill),
                    path_effects=[withStroke(linewidth=1.8, foreground=fill)])
        ax.set_xlim(west, east)
        ax.set_ylim(south, north)
        ax.set_axis_off()
        ax.set_title(f"{spec.title} {column}: {value_text(total)} TWh", fontsize=11, color=look["ink"])

    axes[0].legend(handles=[Patch(facecolor=look["not_modelled"], label="Not modelled")], loc="upper left",
                   frameon=False, fontsize=8, labelcolor=look["ink"])
    bar = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=axes, shrink=0.8, pad=0.01, aspect=30,
                       extend="max" if peak > norm.vmax else "neither")
    bar.set_label(f"{spec.scale_label} [TWh/yr]", fontsize=9, color=look["ink"])
    bar.ax.tick_params(labelsize=8)
    bar.outline.set_visible(False)
    fig.suptitle(f"{re.sub(r'_(INV|[FR]20[0-9]{2})$', '', scenario)}, {year}", fontsize=12, color=look["ink"])
    return fig, axes
