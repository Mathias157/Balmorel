"""
Analysis Script

Will plot different things, depending on command-line input.
Meant to be used with the analyse/analyse.bat shell/batch scripts (Linux/Windows), to ease command writing.

Created on 06.10.2024
@author: Mathias Berg Rosendal, PhD Student at DTU Management (Energy Economics & Modelling)
"""
# ------------------------------- #
#           0. Main CLI           #
# ------------------------------- #

import fnmatch
import itertools
import os
import pickle
import re
import sys
from pathlib import Path
from importlib import resources

import cmcrameri.cm as cmc
import click
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from decouple import config
from functions import (
    collect_adequacy_results,
    format_backcap_adequacy_results,
    format_lole_ens_adequacy_results,
    _scenarios_sorted,
    SCENARIO_SUFFIX_RE,
    _clean_scenario_suffix
)
from functions.explore_transmission import explore_transmission
from functions.costs import combine_capex_opex
from functions.formats import individual_heating_areas, industry_heating_areas
from functions.heatmap import (
    SCENARIO_LABELS,
    SCENARIOS,
    compute_net_import,
    compute_relative_importance,
    get_region_to_country,
    plot_importance_heatmap,
    plot_net_import_heatmap,
    relative_deviation,
)
from functions.map_projection import remove_border, use_equal_area
from functions.pit_storage import get_storage_profiles
from functions.production_consumption_map import (
    COMMODITIES as MAP_COMMODITIES,
    FIGSIZE as MAP_FIGSIZE,
    balance_by_region,
    check_methanation_hydrogen,
    balance_gap,
    plot_production_consumption_map,
    scenario_rows,
    select_year,
)
from gams import GamsWorkspace
from matplotlib.dates import DateFormatter
from matplotlib.patches import Wedge as WedgePatch
from matplotlib.ticker import MaxNLocator, ScalarFormatter
from premailer import transform
from pybalmorel import Balmorel, MainResults
from pybalmorel.formatting import balmorel_colours, mberos_colours
from pybalmorel.utils import symbol_to_df
from pybalmorel import geofiles

# Parameters
GAMS_SYSTEM_DIR = config("GAMS_SYSTEM_DIR")

# The backgrounds pybalmorel's plot_map accepts (its docstring only lists the storages)
MAP_BACKGROUNDS = [
    "H2 Net Export",
    "Elec Net Export",
    "H2 Storage",
    "Elec Storage",
    "Elec Price",
]

# Some formatting
balmorel_colours["SYNFUELPRODUCER"] = "#E8C3A8"
balmorel_colours["DUMMY"] = "#E8C3A8"
balmorel_colours["OTHERGAS"] = "#E8C3A8"
balmorel_colours["RETORTGAS"] = "#E8C3A8"
balmorel_colours["SHALE"] = "#583738"
balmorel_colours["WOOD"] = "#D2A106"
balmorel_colours["WOODWASTE"] = "#D2A106"
balmorel_colours["BIOGASUPGRADING"] = "#E8C3A8"
balmorel_colours["BIOMETHANE"] = "#E8C3A8"
balmorel_colours["BIOGASMETHANATION"] = "#A8D9E8"
balmorel_colours["BIOMETH-DAC"] = "#BA1600"
balmorel_colours["FUEL_TRANSPORT"] = balmorel_colours["WIND-ON"]
balmorel_colours["BIOOIL"] = balmorel_colours["WIND-ON"]
balmorel_colours["H2_TRANSMISSION_CAPITAL_COSTS"] = "#A8D9E8"
balmorel_colours["H2_TRANSMISSION_OPERATIONAL_COSTS"] = "#D3EBF2"
balmorel_colours["HEAT_TRANSMISSION_CAPITAL_COSTS"] = "#ba585b"
balmorel_colours["HEAT_TRANSMISSION_OPERATIONAL_COSTS"] = "#583738"
balmorel_colours["TRANSMISSION_CAPITAL_COSTS"] = "#BA1600"
balmorel_colours["TRANSMISSION_OPERATIONAL_COSTS"] = "#FF2B10"
balmorel_colours["GENERATION_CAPITAL_COSTS"] = "#FFA500"
balmorel_colours["GENERATION_FIXED_COSTS"] = "#D2A106"
balmorel_colours["EV_INFRASTRUCTURE_CAPITAL_COSTS"] = "#6A3D9A"
balmorel_colours["EV_INFRASTRUCTURE_FIXED_COSTS"] = "#B39DDB"
balmorel_colours["GENERATION_FUEL_COSTS"] = "#747474"
balmorel_colours["GENERATION_OPERATIONAL_COSTS"] = "#E5D8D8"
balmorel_colours["GENERATION_UC_COSTS"] = "#FF2B10"
balmorel_colours["ELECTRICITY"] = "#FFD700"
balmorel_colours["HEAT"] = "#BA4E00"
balmorel_colours["GENERATION_CO2_TAX"] = "#141414"
balmorel_colours["GENERATION_CO2_TRANSPORT"] = "#292929"
balmorel_colours = balmorel_colours | mberos_colours

# Define color and marker options
colors = ["b", "r", "g", "c", "m", "y", "k", "orange", "purple", "brown"]
markers = ["o", "s", "^", "v", "D", "*", "p", "h", "X", "P"]

# Create infinite cycles
color_cycle = itertools.cycle(colors)
marker_cycle = itertools.cycle(markers)


@click.group()
@click.option(
    "--overwrite",
    is_flag=True,
    required=False,
    help="Overwrite previous collected results?",
)
@click.option("--dark-style", is_flag=True, required=False, help="Dark plot style")
@click.option(
    "--plot-ext",
    type=str,
    required=False,
    default=".pdf",
    help='The extension of the plots, defaults to ".pdf"',
)
@click.option(
    "--path",
    type=str,
    required=False,
    default=".",
    help='Path to top level of Balmorel folders, defaults to "."',
)
@click.option(
    "--gams-sysdir",
    type=str,
    required=False,
    default=GAMS_SYSTEM_DIR,
    help="Path to GAMS system directory. If none, will look for it in LD_LIBRARY_PATH, which can be set in an .env file",
)
@click.option(
    "--large-plot",
    is_flag=True,
    required=False,
    default=False,
    help="Makes the plots large or small",
)
@click.option(
    "--filters",
    type=str,
    required=False,
    default=None,
    help="Filter string input for .query(...)",
)
@click.pass_context
def CLI(
    ctx,
    overwrite: bool,
    dark_style: bool,
    plot_ext: str,
    path: str,
    gams_sysdir: str,
    large_plot: bool,
    filters: str,
):
    "A CLI to analyse Balmorel results"

    # Store global options in the context object
    ctx.ensure_object(dict)

    # Large or small plot?
    if large_plot:
        plt.rcParams.update({"font.size": 15})

    # Detect which command has been passed
    command = ctx.invoked_subcommand
    is_help = any(arg in sys.argv for arg in ["-h", "--help"])
    if (
        command
        in [
            "all",
            "all-bars",
            "all-profiles",
            "all_maps",
            "costs",
            "combined-costs",
            "cost-change",
            "cap",
            "map",
            "production",
            "capacity-factor",
            "profile",
            "bar-chart",
            "adequacy",
            "sifnaios-profile",
            "vre-seas-prod",
            "fuel",
            "dem",
            "find-h2-synfuel-location",
            "ptes-and-adequacy",
            "get-ts-res",
            "lcoe",
            "scenario-overview",
            "net-import",
            "production-consumption-map",
            "rebuild-pickles",
        ]
    ) and not is_help:
        # Locate results
        print("GAMS system directory: ", gams_sysdir)
        model = Balmorel(path, gams_system_directory=gams_sysdir)
        model.locate_results(suffix_naming_only=True)
        ctx.obj["Balmorel"] = model  # Find Balmorel folder

    else:
        pass

    ctx.obj["overwrite"] = overwrite
    ctx.obj["dark_style"] = dark_style
    if plot_ext[0] != '.':
        plot_ext = '.' + plot_ext
    ctx.obj["plot_ext"] = plot_ext
    ctx.obj["path"] = path
    ctx.obj["plot_path"] = Path(path) / "analysis" / "plots"
    ctx.obj["gams_system_directory"] = gams_sysdir
    ctx.obj["filters"] = filters

    # Make output path if it doesn't exist
    if not Path(ctx.obj["path"] + "/analysis/output").exists():
        Path(ctx.obj["path"] + "/analysis/output").mkdir()

    # Make plot path if it doesn't exist
    if not (ctx.obj["plot_path"].exists()):
        ctx.obj["plot_path"].mkdir()

    # Set global style of plot (only true for plots using function in THIS script)
    if dark_style:
        plt.style.use("dark_background")
        ctx.obj["fc"] = "none"  # Facecolor
        ctx.obj["plot_style_for_modules"] = "dark"  # Plot style for modules
    else:
        ctx.obj["fc"] = "white"
        ctx.obj["plot_style_for_modules"] = "light"  # Plot style for modules


# %% ------------------------------- ###
# 1. Commands          ###
# ------------------------------- ###


@CLI.command()
@click.pass_context
@click.option(
    "--scenario",
    type=str,
    default="",
    help="Scenario name (suffix to MainResults_*.gdx) - will find most recent if empty string",
)
@click.option(
    "--year",
    type=int,
    required=False,
    default=2050,
    help="Which year to plot results",
)
def all(ctx, scenario, year):
    """
    Generate all plots for a specific scenario
    """

    ctx.invoke(all_bars, scenario=scenario)
    ctx.invoke(all_maps, scenario=scenario, year=year)
    ctx.invoke(all_profiles, scenario=scenario, year=year)


@CLI.command()
@click.pass_context
@click.option(
    "--scenario",
    type=str,
    default="",
    help="Scenario name (suffix to MainResults_*.gdx) - will find most recent if empty string",
)
def all_bars(ctx, scenario):
    """
    Generate all bar charts for a specific scenario
    """
    ctx.invoke(
        cap,
        gen=True,
        sto=True,
        filters=f'Scenario == "{scenario}"',
        filename=f"capacities_{scenario}",
    )
    ctx.invoke(
        fuel,
        filters=f'Scenario == "{scenario}"',
        filename=f"fuelconsumption_{scenario}",
    )
    ctx.invoke(
        costs, filters=f'Scenario == "{scenario}"', filename=f"systemcosts_{scenario}"
    )
    ctx.invoke(
        production,
        filters=f'Scenario == "{scenario}"',
        filename=f"production_{scenario}",
    )
    for commodity in ["electricity", "heat", "hydrogen"]:
        ctx.invoke(
            dem,
            commodity=commodity,
            filters=f'Scenario == "{scenario}"',
            filename=f"demand_{scenario}",
        )


@CLI.command()
@click.pass_context
@click.option(
    "--year",
    type=int,
    required=False,
    default=2050,
    help="Which year to plot profiles from",
)
@click.option(
    "--scenario",
    type=str,
    default="",
    help="Scenario name (suffix to MainResults_*.gdx) - will find most recent if empty string",
)
def all_profiles(ctx, year, scenario):
    """
    Generate all profiles for a year (2050 default) and a specific scenario
    """
    m = ctx.obj["Balmorel"]

    for commodity in ["electricity", "heat", "hydrogen"]:
        ctx.invoke(profile, commodity=commodity, scenario=scenario, year=year)


@CLI.command()
@click.pass_context
@click.option(
    "--scenario",
    type=str,
    default="",
    help="Scenario name (suffix to MainResults_*.gdx) - will find most recent if empty string",
)
@click.option(
    "--year",
    type=int,
    required=False,
    default=2050,
    help="Which year to plot results",
)
def all_maps(ctx, scenario, year):
    """
    Generate all maps for a year (2050 default) for a specific scenario
    """

    for commodity in ["Electricity", "Hydrogen"]:
        ctx.invoke(map, commodity=commodity, scenario=scenario, year=year)


@CLI.command()
@click.pass_context
@click.option(
    "--gen",
    "-g",
    is_flag=True,
    default=True,
    required=False,
    help="Plot generation capacities",
)
@click.option(
    "--sto",
    "-s",
    is_flag=True,
    default=True,
    required=False,
    help="Plot storage capacities",
)
@click.option(
    "--include-backup",
    is_flag=True,
    default=False,
    help="Include interpreted backup capacities from the @adequacy function in this plot",
)
@click.option(
    "--backup-nth-max",
    type=int,
    default=3,
    help="The nth-max value used for the @adequacy function, if backup capacities should be included",
)
@click.option(
    "--drop-hydro",
    is_flag=True,
    default=False,
    help="Include hydro-run-of-river in generation capacity plot?",
)
@click.option(
    "--get-df", is_flag=True, default=False, help="Dont plot, just get the dataframe"
)
@click.option(
    "--extra-index", type=str, default="", required=False, help="Extra, comma-separated indices other than scenario and year"
)
@click.option(
    "--columns", type=str, default="Technology", required=False, help="The choice of columns for legend display"
)
@click.option(
    "--filename", type=str, default="capacity", required=False, help="The filename"
)
@click.option(
    "--sorting", type=str, default=None, help="Sort scenario names alphabetically"
)
@click.option(
    "--clean", is_flag=True, default=False, help="Clean R/F20* suffixes away from GREAT scenarios"
)
def cap(
    ctx,
    gen: bool,
    sto: bool,
    include_backup: bool,
    backup_nth_max: int,
    drop_hydro: bool,
    get_df: bool,
    filename: str,
    extra_index: str,
    columns: str,
    sorting: str | None,
    clean: bool
):
    """
    Plot generation or storage capacities
    """
    filters = ctx.obj["filters"]
    if extra_index != '':
        extra_index = extra_index.replace(' ', '').split(',')
    else:
        extra_index = []

    plot_types = {"generation": gen, "storage": sto}
    for key in [key for key in plot_types if plot_types[key]]:
        print("\nPlotting %s capacities.." % key)

        fig, ax = plt.subplots()
        if key == "generation":
            df = collect_results("G_CAP_YCRAF").query(
                'Technology != "H2-STORAGE" and not Technology.str.contains("INTERSEASONAL") and not Technology.str.contains("INTRASEASONAL") and not Generation.str.contains("BACKUP")'
            )
            ax.set_ylabel("Generation Capacity [GW]")
        else:
            df = collect_results("G_STO_YCRAF").query(
                'Technology == "H2-STORAGE" or Technology.str.contains("INTERSEASONAL") or Technology.str.contains("INTRASEASONAL")'
            )
            df.loc[:, "Value"] = df["Value"] / 1e3
            ax.set_ylabel("Storage Capacity [TWh]")

        # Apply exclusion filters
        if filters != None:
            df = df.query(filters)

        # Clean
        if clean:
            df.Scenario = _clean_scenario_suffix(df.Scenario)

        # Sort scenarios
        if sorting == "alphabetic":
            df = sort_scenarios(df)
        elif sorting == "sum":
            scenarios_sorted, _ = _scenarios_sorted(df)
            df.Scenario = df.Scenario.astype("category")
            df.Scenario = df.Scenario.cat.set_categories(scenarios_sorted)

        assert 'Year' not in extra_index and len(df.Year.unique()) == 1, "Several model years detected, but years are not in index!"

        # Pivot
        df = df.pivot_table(
            index=["Scenario"]+extra_index,
            columns=columns,
            values="Value",
            aggfunc="sum",
        )


        if key == "generation":
            # Drop hydro, as it is an invisibly small capacity
            if drop_hydro and "HYDRO-RUN-OF-RIVER" in df.columns:
                df = df.drop(columns="HYDRO-RUN-OF-RIVER")

            # Re-arrange technologies
            # if "Technology" not in str(filters):
            #     cols = df.columns
            #     cols = cols[
            #         (cols != "WIND-OFF")
            #         & (cols != "SYNFUELPRODUCER")
            #         & (cols != "ELECTROLYZER")
            #     ]
            #     cols = list(cols) + ["WIND-OFF", "ELECTROLYZER"]
            # else:
            cols = list(df.columns)

            # Include interpreted backup capacity
            if include_backup:
                for scenario in df.index.unique():
                    df.loc[scenario, "BACKUP"] = 0
                    try:
                        f = (
                            pd
                            .read_csv(
                                "analysis/output/%s_backcapN%d.csv"
                                % (scenario, backup_nth_max)
                            )
                            .drop(columns="Region")
                            .sum()
                        )

                        for commodity in f.index:
                            df.loc[scenario, "BACKUP"] += f[commodity] / 1e3
                    except FileNotFoundError:
                        print("No backup capacity for scenario %s" % scenario)
                balmorel_colours["BACKUP"] = "#000000"
                cols = cols + ["BACKUP"]

            df = df.loc[:, cols]

        if get_df:
            df.to_csv(ctx.obj['plot_path'].joinpath('../output/get_df_output.csv'))
            return df

        if columns == 'Technology' or columns == "Fuel":
            df.plot(ax=ax, kind="bar", stacked=True, color=balmorel_colours)
        else:
            df.plot(ax=ax, kind="bar", stacked=True)


        ax.set_xlabel('')
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncols=2)

        fig, ax = plot_style(fig, ax, "%s_%s" % (key, filename), legend=False)


@CLI.command()
@click.pass_context
@click.option(
    "--get-df", is_flag=True, default=False, help="Dont plot, just get the dataframe"
)
def fuel(ctx, get_df: bool, filename: str = "fuelconsumption"):
    """
    Plot fuel consumption
    """
    filters = ctx.obj["filters"]

    print("\nPlotting fuel consumption..")

    fig, ax = plt.subplots()
    ax.set_ylabel("Fuel Consumption [TWh]")

    df = (
        collect_results("F_CONS_YCRA")
        .pipe(lambda x: x.query(filters) if filters != None else x)
        .pipe(sort_scenarios)
        .pivot_table(
            index=["Scenario", "Year"], columns="Fuel", values="Value", aggfunc="sum"
        )
    )

    if get_df:
        return df

    df.plot(ax=ax, kind="bar", stacked=True)

    fig, ax = plot_style(fig, ax, filename)


@CLI.command()
@click.pass_context
@click.argument("commodity", type=str)
def dem(ctx, commodity: str, filename: str = "demand"):
    """
    Plot fuel consumption
    """
    filters = ctx.obj["filters"]

    print("\nPlotting %s demand.." % commodity)

    symbol = {
        "electricity": "EL_DEMAND_YCR",
        "hydrogen": "H2_DEMAND_YCR",
        "heat": "H_DEMAND_YCRA",
    }

    fig, ax = plt.subplots()
    ax.set_ylabel("%s Demand [TWh]" % (commodity.capitalize()))

    df = collect_results(symbol[commodity.lower()])

    if filters != None:
        df = df.query(filters)

    (
        df.pivot_table(
            index=["Scenario", "Year"],
            columns="Category",
            values="Value",
            aggfunc="sum",
        ).plot(ax=ax, kind="bar", stacked=True)
    )

    fig, ax = plot_style(fig, ax, f"{commodity.lower()}_{filename}")


@CLI.command()
@click.pass_context
@click.option(
    "--get-df",
    is_flag=True,
    required=False,
    default=False,
    help="Dont plot, just get the dataframe",
)
@click.option(
    "--filename", type=str, default="production", required=False, help="The filename"
)
@click.option(
    "--columns",
    default="Technology",
    required=False,
    help="What to put in legend - select 'catbysector' to categorise production by individual heating / district heating / industry",
)
@click.option(
    "-n",
    "--normalise",
    is_flag=True,
    required=False,
    default=False,
    help="Normalise production across scenarios",
)
def production(
    ctx,
    get_df: bool,
    filename: str,
    columns: str,
    normalise: bool,
):
    """
    Plot production
    """
    print("\nPlotting commodity production..")

    df = collect_results("PRO_YCRAGF")

    filters = ctx.obj["filters"]
    if filters is not None:
        df = df.query(filters)

    if columns.lower() == "catbysector":
        df["Sector"] = df["Commodity"]
        heat_idx = df["Commodity"] == "HEAT"
        df.loc[heat_idx, "Sector"] = df.loc[heat_idx, "Area"].apply(
            lambda x: (
                "INDUSTRY"
                if x in industry_heating_areas
                else "INDIVIDUAL"
                if x in individual_heating_areas
                else "DISTRICT_HEATING"
            )
        )
        columns = "Sector"
        balmorel_colours["DISTRICT_HEATING"] = "#ed8989ff"
        balmorel_colours["INDUSTRY"] = "#8993edff"
        balmorel_colours["INDIVIDUAL"] = "#89edbaff"

    df = sort_scenarios(df).pivot_table(
        index=["Year", "Commodity", "Scenario"],
        columns=columns,
        values="Value",
        aggfunc=lambda x: np.sum(x),
    )

    if normalise:
        df = df.div(df.sum(axis=1), axis=0)

    if get_df:
        return df

    fig, ax = plt.subplots()

    (
        df.plot(ax=ax, kind="bar", stacked=True, color=balmorel_colours).set_ylabel(
            "Production [TWh]"
        )
    )

    # Y limits were a bit too tight
    ylims = ax.get_ylim()
    ax.set_ylim(ylims[0], ylims[1] * 1.05)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncols=2)

    fig, ax = plot_style(fig, ax, filename, legend=False)


@CLI.command()
@click.pass_context
@click.option(
    "--technology",
    "-t",
    type=str,
    default="",
    help="Comma-separated Technology group(s) to compute capacity factor for (default: all)",
)
@click.option(
    "--columns",
    default="Technology",
    required=False,
    help="What to break the capacity factor down by - 'Technology' (aggregated group, default) or "
    "'Generation' (the specific technology within a Technology group)",
)
@click.option(
    "--extra-index",
    type=str,
    default="",
    required=False,
    help="Extra, comma-separated indices other than scenario and year",
)
@click.option(
    "--get-df", is_flag=True, default=False, help="Dont plot, just get the dataframe"
)
@click.option(
    "--filename", type=str, default="capacity_factor", required=False, help="The filename"
)
def capacity_factor(
    ctx,
    technology: str,
    columns: str,
    extra_index: str,
    get_df: bool,
    filename: str,
):
    """
    Plot capacity factor of generation technologies.

    Capacity factor = Production / (Capacity * hours in year), computed from
    G_CAP_YCRAF (capacity, GW) and PRO_YCRAGF (production, TWh). Both symbols
    share the same Year/Country/Region/Area/Generation/Fuel/Commodity/Technology
    index, so they are summed to the requested --columns granularity separately
    before dividing (summing capacity factors themselves would over/under-weight
    areas and technologies unevenly).

    'Technology' is the aggregated technology group (e.g. WIND-ON, SOLAR-PV);
    'Generation' is the specific technology within that group. Use
    --columns Generation to break capacity factor down by specific technology
    instead of the aggregated group.
    """
    print("\nPlotting capacity factor..")

    filters = ctx.obj["filters"]
    if extra_index != "":
        extra_index = extra_index.replace(" ", "").split(",")
    else:
        extra_index = []

    cap = collect_results("G_CAP_YCRAF")
    pro = collect_results("PRO_YCRAGF")

    if technology != "":
        techs = technology.replace(" ", "").split(",")
        cap = cap.query("Technology in @techs")
        pro = pro.query("Technology in @techs")

    if filters is not None:
        cap = cap.query(filters)
        pro = pro.query(filters)

    index_cols = [
        "Scenario",
        "Year",
        "Country",
        "Region",
        "Area",
        "Generation",
        "Fuel",
        "Commodity",
        "Technology",
    ]

    cap_agg = (
        cap.groupby(index_cols, as_index=False)["Value"]
        .sum()
        .rename(columns={"Value": "Capacity_GW"})
    )
    pro_agg = (
        pro.groupby(index_cols, as_index=False)["Value"]
        .sum()
        .rename(columns={"Value": "Production_TWh"})
    )

    df = cap_agg.merge(pro_agg, on=index_cols, how="outer").fillna(0)

    group_cols = ["Scenario", "Year", columns] + extra_index
    df = sort_scenarios(df).groupby(group_cols, as_index=False)[
        ["Capacity_GW", "Production_TWh"]
    ].sum()

    gw_to_twh_per_year = 8760 / 1e3  # 1 GW running for a full year = 8.76 TWh
    df["CapacityFactor"] = df["Production_TWh"] / (
        df["Capacity_GW"] * gw_to_twh_per_year
    )
    df.loc[df["Capacity_GW"] == 0, "CapacityFactor"] = np.nan

    df = df.pivot_table(
        index=["Scenario", "Year"] + extra_index,
        columns=columns,
        values="CapacityFactor",
    )

    if get_df:
        return df

    fig, ax = plt.subplots()
    if columns in ("Technology", "Fuel"):
        df.plot(ax=ax, kind="bar", color=balmorel_colours)
    else:
        df.plot(ax=ax, kind="bar")
    ax.set_ylabel("Capacity Factor [-]")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncols=2)

    fig, ax = plot_style(fig, ax, filename, legend=False)


def expand_scenario_patterns(scenarios: tuple, scenario_names: list) -> tuple:
    """Expand glob patterns (e.g. '*_R2040') against located scenario names.

    Plain names are kept as-is, so a missing one is still reported as missing.
    """
    expanded = []
    for sc in scenarios:
        if any(char in sc for char in "*?["):
            matches = sorted(fnmatch.filter(scenario_names, sc))
            if not matches:
                print("Warning: --scenarios pattern '%s' matched no results" % sc)
            expanded.extend(matches)
        else:
            expanded.append(sc)
    return tuple(dict.fromkeys(expanded))


class MissingScenarioResultsError(Exception):
    """Raised by combined_costs when one or more requested scenarios are
    missing their _INV and/or R20YY-suffixed MainResults file.

    partial: DataFrame of the scenarios that resolved successfully, so a
    caller (e.g. scenario_overview) can still use what did compute.
    missing: the R20YY-suffixed scenario names that could not be resolved.
    """

    def __init__(self, missing: list, partial: pd.DataFrame):
        self.missing = missing
        self.partial = partial
        super().__init__("Missing MainResults for scenarios: %s" % ", ".join(missing))


@CLI.command()
@click.pass_context
@click.option(
    "--get-df",
    is_flag=True,
    required=False,
    default=False,
    help="Dont plot, just get the dataframe",
)
@click.option(
    "--columns", required=False, default="Category", help="What to display in legend"
)
@click.option(
    "--filter",
    type=str,
    default="",
    help="Search string for selecting $filter_ptes_caps files",
)
@click.option(
    "--filename", type=str, default="combinedcosts", required=False, help="The filename"
)
@click.option(
    "--scenarios",
    multiple=True,
    required=False,
    default=SCENARIOS,
    help="R20YY-suffixed scenario names to combine investment + operational costs for. "
    "Glob patterns are expanded against the located results, e.g. --scenarios '*_R2040'",
)
def combined_costs(ctx, get_df: bool, columns: str, filter: str, filename: str, scenarios: tuple):
    """
    Combine capacity-related costs (from each scenario's investment run,
    MainResults_%scenario%_INV.gdx) with operational costs (from the
    corresponding rolling run, MainResults_%scenario%_R20YY.gdx) into one
    system-cost breakdown per scenario.

    Raises MissingScenarioResultsError if any scenario is missing either
    its investment or rolling MainResults file - callers that want to
    tolerate partial data (e.g. scenario_overview) should catch it and use
    its .partial/.missing attributes.
    """
    print("\nPlotting combined costs..")

    df = collect_results("OBJ_YCR")
    scenario_names = ctx.obj["Balmorel"].scenario_names
    scenarios = expand_scenario_patterns(scenarios, scenario_names)

    if filter != '':
        df = df.query(filter)

    combined, missing = combine_capex_opex(df, scenario_names, scenarios)

    filters = ctx.obj["filters"]
    if filters is not None:
        combined = combined.query(filters)

    combined = sort_scenarios(combined).pivot_table(
        index=["Scenario", "Year"],
        columns=columns,
        values="Value",
        aggfunc=lambda x: np.sum(x) / 1e3,
    )

    if missing:
        # Raised even for a --get-df caller (not just plotting) - .partial
        # is already in the same pivoted shape a successful call returns,
        # so a caller that wants to tolerate gaps (e.g. scenario_overview)
        # can use it exactly like a normal result.
        print(MissingScenarioResultsError(missing=missing, partial=combined))

    if get_df:
        return combined

    fig, ax = plt.subplots()

    (
        combined.plot(ax=ax, kind="bar", stacked=True, color=balmorel_colours).set_ylabel(
            "System Costs [B€]"
        )
    )

    # Y limits were a bit too tight
    ylims = ax.get_ylim()
    ax.set_ylim(ylims[0], ylims[1] * 1.05)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncols=2)

    fig, ax = plot_style(fig, ax, filename, legend=False)


@CLI.command()
@click.pass_context
@click.option(
    "--get-df",
    is_flag=True,
    required=False,
    default=False,
    help="Dont plot, just get the dataframe",
)
@click.option(
    "--columns", required=False, default="Category", help="What to display in legend"
)
@click.option(
    "--filename", type=str, default="systemcosts", required=False, help="The filename"
)
def costs(ctx, get_df: bool, columns: str, filename: str):
    """
    Plot system costs
    """
    print("\nPlotting system costs..")

    df = collect_results("OBJ_YCR")

    filters = ctx.obj["filters"]
    if filters is not None:
        df = df.query(filters)

    df = sort_scenarios(df).pivot_table(
        index=["Scenario", "Year"],
        columns=columns,
        values="Value",
        aggfunc=lambda x: np.sum(x) / 1e3,
    )

    if get_df:
        return df

    fig, ax = plt.subplots()

    (
        df.plot(ax=ax, kind="bar", stacked=True, color=balmorel_colours).set_ylabel(
            "System Costs [B€]"
        )
    )

    # Y limits were a bit too tight
    ylims = ax.get_ylim()
    ax.set_ylim(ylims[0], ylims[1] * 1.05)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncols=2)

    fig, ax = plot_style(fig, ax, filename, legend=False)


@CLI.command()
@click.pass_context
@click.option(
    "--no-capex",
    is_flag=True,
    default=False,
    help="Filter capital and fixed costs out of LCOE calculations",
)
def LCOE(ctx, no_capex, lat_lims: tuple = (32, 72), lon_lims: tuple = (-11, 35)):
    """
    Plot map of system levelised cost of energy.

    lat_lims: Set to European boundary
    lon_lims: Set to European boundary
    """

    # Extract data
    df_prod = ctx.invoke(production, get_df=True, columns="Region").pivot_table(
        index=["Scenario", "Year"], aggfunc="sum"
    )

    if no_capex:
        query_string = 'Category not in ["GENERATION_CAPITAL_COSTS", "GENERATION_FIXED_COSTS", "TRANSMISSION_CAPITAL_COSTS", "H2_TRANSMISSION_CAPITAL_COSTS", "EV_INFRASTRUCTURE_CAPITAL_COSTS", "EV_INFRASTRUCTURE_FIXED_COSTS"]'
        if ctx.obj["filters"] is None:
            ctx.obj["filters"] = query_string
        else:
            ctx.obj["filters"] = ctx.obj["filters"] + " and " + query_string

    # Convert to M€
    df_costs = ctx.invoke(costs, get_df=True, columns="Region") * 1e3

    # Calculate LCOEs
    lcoe = df_costs / df_prod
    system_lcoe = df_costs.sum(axis=1) / df_prod.sum(axis=1)

    # Plot maps per scenario and year
    with resources.path(geofiles, "2024 BalmorelMap.geojson") as fspath:
        _ = fspath.stat()

    # Make maps
    gf = gpd.read_file(fspath).rename(columns={"id": "Region"})

    for ind in lcoe.index:
        lcoe_temp = lcoe.loc[ind].reset_index()
        lcoe_temp.columns = ["Region", "Value"]
        temp = gf.merge(lcoe_temp, on="Region")
        fig, ax = plt.subplots()
        temp.plot(
            column="Value",
            ax=ax,
            cmap=cmc.batlow,  # pyright: ignore
            vmin=5,
            vmax=40,
            legend=True,
            label=True,
            legend_kwds={"label": "€/MWh"},
        )
        temp.apply(
            lambda x: ax.annotate(
                text=round(x["Value"]),
                xy=x.geometry.centroid.coords[0],
                ha="center",
                color="white",
                bbox={"facecolor": "#00000054", "pad": 1, "linewidth": 0},
            ),
            axis=1,
        )
        ax.set_title(", ".join(ind) + f"\nAverage: {system_lcoe.loc[ind]:02.0f} €/MWh")
        ax.set_xlim(lon_lims)
        ax.set_ylim(lat_lims)
        ax.axes.set_axis_off()  # pyright: ignore
        plot_style(fig, ax, f"lcoe_{ind[0]}_{ind[1]}", figsize=(12, 7), legend=False)


@CLI.command()
@click.pass_context
@click.option(
    "--year",
    type=int,
    required=False,
    default=2050,
    help="Which year to plot results",
)
def scenario_overview(ctx, year: int):
    """
    Plot a heatmap of relative importance across outputs and scenarios
    """
    model = ctx.obj["Balmorel"]
    model.collect_results(suffix_naming_only=True)
    res = model.results

    outputs = [
        "Production",
        "System Costs",
        "CO$_2$ Emissions",
        "Curtailment",
        "Generation Capacity",
        "Storage Power Capacity",
        "Peak Generation Production",
        "Elec. Battery Production",
        "Elec. Battery Capacity",
        "V2G",
        "Demand Response Use",
        "Thermal Storage Production",
        "Hydro Production",
        "H2 Storage Production",
        "Elec. PV Production",
        "Elec. Onshore Wind Production",
        "Elec. Offshore Wind Production",
        "Elec. Transmission Flow",
        "Elec. Transmission Capacity",
        "Heat Pump Capacity",
        "Heat Pump Production",
        "H2 Green Capacity",
        "H2 Green Production",
        "H2 Transmission Flow",
        "H2 Transmission Capacity",
    ]

    output_symbol = {
        "Production": "PRO_YCRAGF",
        "CO$_2$ Emissions" : "EMI_YCRAG",
        "Curtailment": "CURT_YCRAGF",
        "Generation Capacity": "G_CAP_YCRAF",
        "Storage Power Capacity": "G_CAP_YCRAF",
        "Peak Generation Production": "PRO_YCRAGF",
        "Elec. Battery Production": "G_CAP_YCRAF",
        "Elec. Battery Capacity": "G_CAP_YCRAF",
        "V2G" : "V2G_FLEX_Y",
        "Demand Response Use": "DR_FLEX_Y",
        "Thermal Storage Production": "PRO_YCRAGF",
        "Hydro Production": "PRO_YCRAGF",
        "H2 Storage Production": "PRO_YCRAGF",
        "Elec. PV Production": "PRO_YCRAGF",
        "Elec. Onshore Wind Production": "PRO_YCRAGF",
        "Elec. Offshore Wind Production": "PRO_YCRAGF",
        "Elec. Transmission Flow": "X_FLOW_YCR",
        "Elec. Transmission Capacity": "X_CAP_YCR",
        "Heat Pump Capacity": "G_CAP_YCRAF",
        "Heat Pump Production": "PRO_YCRAGF",
        "H2 Green Capacity": "G_CAP_YCRAF",
        "H2 Green Production": "PRO_YCRAGF",
        "H2 Transmission Flow": "XH2_FLOW_YCR",
        "H2 Transmission Capacity": "XH2_CAP_YCR",
    }

    filters = {
        "Generation Capacity": 'not Technology.str.contains("STORAGE")',
        "Storage Power Capacity": 'Technology.str.contains("STORAGE")',
        "Elec. Battery Capacity": 'Generation.str.contains("ELEC_BAT")',
        "Peak Generation Production": 'Generation.str.contains("BACKUP")',
        "Elec. Battery Production": 'Generation.str.contains("ELEC_BAT")',
        "Thermal Storage Production": 'Technology.str.contains("STORAGE") and Commodity == "HEAT"',
        "Hydro Production": 'Technology.str.contains("HYDRO")',
        "H2 Storage Production": 'Technology == "H2-STORAGE"',
        "Elec. PV Production": 'Technology == "SOLAR-PV"',
        "Elec. Onshore Wind Production": 'Technology == "WIND-ON"',
        "Elec. Offshore Wind Production": 'Technology == "WIND-OFF"',
        "Heat Pump Capacity": 'Generation.str.contains("HP_ELEC")',
        "Heat Pump Production": 'Generation.str.contains("HP_ELEC")',
        "H2 Green Capacity": 'Technology == "ELECTROLYZER"',
        "H2 Green Production": 'Technology == "ELECTROLYZER"',
    }

    # "System Costs" is handled separately below: it needs to combine two
    # MainResults files (_INV and _R20YY) per scenario via combined_costs,
    # which requires a Click context that compute_relative_importance (no
    # ctx) can't provide, so it can't go through the generic output loop.
    compute_outputs = [output for output in outputs if output != "System Costs"]

    rel_dev, rel_range = compute_relative_importance(
        res=res,
        scenarios=SCENARIOS,
        regions="all",
        year=year,
        outputs=compute_outputs,
        output_symbol=output_symbol,
        filters=filters,
    )

    try:
        combined = ctx.invoke(combined_costs, get_df=True, scenarios=tuple(SCENARIOS))
    except MissingScenarioResultsError as e:
        print(
            "Warning: missing MainResults for System Costs of scenario(s): %s "
            "(will show as NaN)" % ", ".join(e.missing)
        )
        combined = e.partial

    if str(year) in combined.index.get_level_values("Year"):
        system_costs = combined.xs(str(year), level="Year").sum(axis=1)
    else:
        system_costs = pd.Series(dtype=float)
    system_costs = system_costs.reindex(SCENARIOS)
    system_costs.name = "System Costs"

    system_rel_dev, system_rel_range = relative_deviation(system_costs.to_frame())
    rel_dev = pd.concat([rel_dev, system_rel_dev], axis=1)[outputs]
    rel_range = pd.concat([rel_range, system_rel_range])[outputs]

    fig_heat = plot_importance_heatmap(
        rel_dev,
        rel_range,
        title="Scenario Overview — relative deviation from mean",
        scenario_labels=SCENARIO_LABELS,
    )
    fig_heat.savefig(
        ctx.obj["plot_path"] / f"scenario_overview{ctx.obj['plot_ext']}",
        dpi=300,
        facecolor=ctx.obj["fc"],
        bbox_inches='tight'
    )


@CLI.command()
@click.pass_context
@click.option(
    "--year",
    type=int,
    required=False,
    default=2050,
    help="Which year to plot results",
)
def net_import(ctx, year: int):
    """
    Plot a heatmap of net import per country across scenarios
    """
    model = ctx.obj["Balmorel"]
    model.collect_results(suffix_naming_only=True)
    res = model.results

    missing_scenarios = [s for s in SCENARIOS if s not in model.scenario_names]

    region_to_country = get_region_to_country(model)

    df_y = compute_net_import(
        res=res,
        scenarios=SCENARIOS,
        year=year,
        region_to_country=region_to_country,
        missing_scenarios=missing_scenarios,
    )

    fig_heat = plot_net_import_heatmap(
        df_y,
        title="Net Import per Country",
        scenario_labels=SCENARIO_LABELS,
    )
    fig_heat.savefig(
        ctx.obj["plot_path"] / f"net_import_heatmap{ctx.obj['plot_ext']}",
        dpi=300,
        facecolor=ctx.obj["fc"],
    )


@CLI.command()
@click.pass_context
@click.argument("result", type=str, required=True)
def matrix(ctx, result: str):
    """Generate a matrix of results with N rows and M columns"""

    if result.lower() == "costs":
        df = ctx.invoke(costs, get_df=True).sum(axis=1)
    elif result.lower() == "gencap":
        df = ctx.invoke(cap, gen=True, sto=False, get_df=True).sum(axis=1)
    elif result.lower() == "stocap":
        df = ctx.invoke(cap, sto=True, gen=False, get_df=True).sum(axis=1)
    elif result.lower() == "fuel":
        df = ctx.invoke(fuel, get_df=True).sum(axis=1)
    else:
        raise ValueError(f"{result} option not added to matrix function yet.")

    df.index = pd.Series(
        df.index.str
        .replace("base", "N99M99")
        .str.replace("N2_", "N2M2_")
        .str.replace("N10_", "N10M10_")
        .str.replace("N30_", "N30M30_")
        .str.replace("N50_", "N50M50_")
        .str.replace("N70_", "N70M70_")
    )

    N = df.index.str.extract(r"(N\d*)")
    M = df.index.str.extract(r"(M\d*)")
    df.index = pd.MultiIndex.from_arrays((N[0], M[0]), names=("N", "M"))
    df = pd.DataFrame({"": df.values}, index=df.index).pivot_table(
        index="N", columns="M", values=""
    )
    df.index.name = ""
    df.columns.name = ""

    df.to_csv("analysis/output/matrix_results.csv")


@CLI.command()
@click.pass_context
@click.option(
    "--sc-group",
    type=str,
    required=True,
    default=None,
    help="Groups of scenarios, with groups separated by ; and scenarios by ,",
)
@click.option(
    "--group-names",
    type=str,
    required=True,
    default=None,
    help="Scenario group names separated by ;",
)
@click.option(
    "--filename", type=str, required=False, default=None, help="Output filename"
)
def cost_change(ctx, sc_group: str, group_names: str, filename: str):
    """
    Plot change in system costs between scenarios
    """
    filters = ctx.obj["filters"]
    print("\nPlotting system costs..")

    df = collect_results("OBJ_YCR")

    all_scenarios = sc_group.replace(" ", "").replace(";", ",").split(",")
    scenario_groups = sc_group.replace(" ", "").split(";")
    group_names = group_names.split(";")

    if filters != None:
        df = df.query(filters + " Scenario in %s" % str(all_scenarios))
    else:
        df = df.query("Scenario in %s" % str(all_scenarios))

    df = sort_scenarios(df)

    fig, ax = plt.subplots(figsize=(0.2, 0.3))

    n = 0
    colors = ["r", "k"]
    for group in group_names:
        # Filter
        scenarios = scenario_groups[n].split(",")
        temp = df.pivot_table(
            index="Scenario", values="Value", aggfunc=lambda x: np.sum(x) / 1e3
        ).loc[scenarios]

        # Replace scenario names with resolution
        scenarios = (
            pd.Series(scenarios).str.replace("base", "N99").str.extract(r"([N]\d*)")[0]
        )

        temp.index = scenarios
        temp.plot(ax=ax, color=colors[n])
        # print(temp.to_csv('analysis/output/%s_cost_change.csv'%group_names[n]))

        n += 1

    ax.set_xticks(np.arange(len(scenarios)))
    ax.set_xticklabels(scenarios)
    # Y limits were a bit too tight
    ylims = ax.get_ylim()
    ax.legend(
        group_names,
        loc="lower center",
        bbox_to_anchor=(0.5, 1.01),
        ncol=len(group_names),
    )
    # ax.set_ylim(ylims[0], ylims[1]*1.05)
    ax.set_ylim(5.4, 6.4)
    ax.set_ylabel("System Costs [B€]")
    # ax.set_xlabel('Resolution in # of Nodes')
    ax.set_xlabel("")

    if filename == None:
        filename = "systemcost_changes"

    fig, ax = plot_style(fig, ax, filename, legend=False)


@CLI.command()
@click.pass_context
@click.argument("scenario_search_string", type=str)
def electrolyser_vre_correlation(ctx, scenario_search_string):
    """
    Calculates how much electrolyser production there is
    when VRE or backup generation occur
    """

    path = Path(".")
    files = [
        file.name
        for file in path.glob(f"**/model/MainResults{scenario_search_string}.gdx")
    ]
    paths = [
        str(file.parent)
        for file in path.glob(f"**/model/MainResults{scenario_search_string}.gdx")
    ]

    for i, scenario in enumerate(files):
        res = MainResults(scenario, paths[i], system_directory=ctx.obj["gams_system_directory"])
        df = res.get_result("PRO_YCRAGFST")
        df = df.query(
            '(Generation.str.contains("BACKUP") and Commodity == "ELECTRICITY") or Technology in ["ELECTROLYZER", "WIND-OFF", "WIND-ON", "SOLAR-PV", "SYNFUELPRODUCER"]'
        ).pivot_table(
            index=["Season", "Time"],
            columns="Technology",
            values="Value",
            aggfunc="sum",
            fill_value=0,
        )

        # Total production
        elys = df["ELECTROLYZER"].sum()
        vre = df[["WIND-OFF", "WIND-ON", "SOLAR-PV"]].sum().sum()
        back = df[
            [
                col
                for col in df.columns
                if col
                not in [
                    "WIND-OFF",
                    "WIND-ON",
                    "SOLAR-PV",
                    "ELECTROLYZER",
                    "SYNFUELPRODUCER",
                    "BOILERS",
                ]
            ]
        ]
        print("Electricity backup: ", back.columns)
        back = back.sum(axis=1)
        back_sum = back.sum()

        print(20 * "=")
        print("Scenario", scenario)
        print("Weighted average of VRE production when electrolyser produces:")
        print(
            (
                df["ELECTROLYZER"] * df[["WIND-OFF", "WIND-ON", "SOLAR-PV"]].sum(axis=1)
            ).sum()
            / (vre + elys)
        )
        print("Weighted average of backup production when electrolyser produces:")
        print((df["ELECTROLYZER"] * back).sum() / (vre + back_sum))
        print("Weighted average of VRE production when synfuelproducer produces:")
        print(
            (
                df["SYNFUELPRODUCER"]
                * df[["WIND-OFF", "WIND-ON", "SOLAR-PV"]].sum(axis=1)
            ).sum()
            / (vre + elys)
        )
        print("Weighted average of backup production when synfuelproducer produces:")
        print((df["SYNFUELPRODUCER"] * back).sum() / (vre + back_sum))


@CLI.command()
@click.pass_context
@click.argument("commodity", type=str)
@click.argument("scenario", type=str)
@click.argument("node", type=str, default="all")
@click.argument("year", type=int, default=2050)
@click.option(
    "--columns",
    type=str,
    default="Technology",
    help="Which parameter to stack, either 'Technology' or 'Fuel'",
)
@click.option(
    "--filename",
    type=str,
    default="",
    required=False,
    help="Name of outputted figure",
)
def profile(ctx, commodity: str, scenario: str, node: str, year: int, columns: str, filename: str):
    """Plot energy balance of electricity, heat or hydrogen"""

    m = ctx.obj["Balmorel"]

    model_path = os.path.join(ctx.obj["path"], m.scname_to_scfolder[scenario], "model")

    # Get mainresults files
    res = MainResults(
        f"MainResults_{scenario}.gdx",
        paths=model_path,
        system_directory=ctx.obj["gams_system_directory"],
    )

    figs, axes = res.plot_profiles(
        commodity,
        year,
        scenario,
        region=node,
        style=ctx.obj["plot_style_for_modules"],
        columns=columns,
    )

    if node != "all":
        scenario += "_" + node

    if filename == "":
        filename = f"profile_{commodity + '-' + str(year) + '-' + scenario}"

    for idx, _ in enumerate(figs):
        plot_style(
            figs[idx],
            axes[idx],
            filename + f'_{idx}'
        )


@CLI.command()
@click.pass_context
@click.argument("commodity", type=str)
@click.argument("scenario", type=str)
@click.argument("year", type=int, default=2050)
@click.argument("geofile", type=str, default=None)
@click.argument("geofile_region_column", type=str, default="id")
@click.argument("lon-lims", type=list, default=[7.8, 13])
@click.argument("lat-lims", type=list, default=[54.4, 58])
@click.option("--lines", type=str, default="UtilizationYear")
@click.option("--generation", type=str, default="Production")
@click.option(
    "--background",
    type=click.Choice(MAP_BACKGROUNDS, case_sensitive=False),
    default=None,
    help="What to colour the regions by. Net export is annual export minus import, so importers are negative",
)
@click.option(
    "--background-max",
    type=click.FloatRange(min=0, min_open=True),
    default=None,
    help="Maximum of the background colour scale, to share it between figures. Net export scales go from -max to max, the others from 0 to max",
)
@click.option(
    "--no-pies",
    is_flag=True,
    help="Leave out the generation pies. Writes the background values on the regions instead, if there is a background",
)
def map(
    ctx,
    commodity: str,
    scenario: str,
    year: int,
    geofile: str,
    geofile_region_column: str,
    lon_lims: list,
    lat_lims: list,
    lines: str,
    generation: str,
    background: str,
    background_max: float,
    no_pies: bool,
):
    """
    Plot transmission maps for electricity or hydrogen

    The lines show utilisation, flow or capacity, the pies generation, and the
    regions can be coloured by e.g. net export:

    analyse map hydrogen base_R2050 --background "H2 Net Export" --lines FlowYear --no-pies
    """

    if background_max is not None and background is None:
        raise click.UsageError("--background-max needs a --background")

    model = ctx.obj["Balmorel"]
    model_path = os.path.join(
        ctx.obj["path"], model.scname_to_scfolder[scenario], "model"
    )

    # Get mainresults files
    res = MainResults(
        "MainResults_%s.gdx" % scenario,
        paths=model_path,
        system_directory=ctx.obj["gams_system_directory"],
    )

    if geofile == "analysis/geofiles/municipalities.gpkg":
        geofile, geofile_region_column = get_geofile(scenario, model_path)

    # Pie radius for comparing scenarios
    pie_radius_max = 1.5

    background_kwargs = {}
    if background is not None:
        # The labels sit where the pies do, so only one of them can be shown
        background_kwargs["background_label_show"] = no_pies
        if background_max is not None:
            background_min = -background_max if "Net Export" in background else 0
            background_kwargs["background_scale"] = [background_min, background_max]

    fig, ax = res.plot_map(
        scenario,
        year,
        commodity.capitalize(),
        path_to_geofile=geofile,
        geo_file_region_column=geofile_region_column,
        lines=lines,
        generation=None if no_pies else generation,
        background=background,
        style=ctx.obj["plot_style_for_modules"],
        pie_radius_max=pie_radius_max,
        pie_radius_min=0.2,
        regions_model_color="lightgray",
        regions_ext_color="lightgray",
        **background_kwargs,
    )
    # Default input is zooming in on Denmark
    # ax.set_xlim(lon_lims)
    # ax.set_ylim(lat_lims)

    filename = commodity + "-" + str(year) + "-" + scenario
    if background is not None:
        filename += "-" + background.lower().replace(" ", "_")

        # plot_map puts a tick at every 2 units, whatever the range of the scale
        for cax in fig.axes:
            if cax.get_ylabel().startswith(background):
                cax.yaxis.set_major_locator(MaxNLocator(nbins=10))
                cax.yaxis.set_major_formatter(ScalarFormatter())

        # ..and draws the labels below the lines
        for label in ax.texts:
            label.set_zorder(10)

    remove_border(ax)
    # Other geofiles keep lon/lat, as the European frame wouldn't fit them
    if geofile is None:
        use_equal_area(fig, ax)

    fig.savefig(
        "analysis/plots/map_%s%s" % (filename, ctx.obj["plot_ext"]),
           transparent=True
    )

    return fig, ax


@CLI.command()
@click.pass_context
@click.argument(
    "commodity", type=click.Choice(list(MAP_COMMODITIES), case_sensitive=False)
)
@click.argument("scenario", type=str)
@click.option(
    "--year",
    type=int,
    required=False,
    default=None,
    help="Which year to plot. Only needed for scenarios with several years, i.e. _INV",
)
@click.option(
    "--vmax",
    type=click.FloatRange(min=0, min_open=True),
    required=False,
    default=None,
    help="Maximum of the colour scale [TWh], to share it between figures",
)
@click.option(
    "--filename",
    type=str,
    required=False,
    default=None,
    help="The filename, defaults to <commodity>_map_<scenario>",
)
def production_consumption_map(
    ctx, commodity: str, scenario: str, year: int, vmax: float, filename: str
):
    """
    Map production and consumption of a commodity per region, side by side

    SCENARIO is a full scenario name, e.g. base_R2050. The values behind the
    maps are written to analysis/output.
    """
    symbols = ["PRO_YCRAGF", MAP_COMMODITIES[commodity].demand_symbol]
    results = [collect_results(symbol) for symbol in symbols]

    # Each symbol is cached on its own date, so two caches can hold different runs
    cache_dates = ", ".join(
        "%s.pkl from %s"
        % (
            symbol,
            pd.Timestamp.fromtimestamp(
                (Path(ctx.obj["path"]) / "analysis" / "files" / f"{symbol}.pkl")
                .stat()
                .st_mtime
            ).strftime("%Y-%m-%d %H:%M"),
        )
        for symbol in symbols
    )
    print(f"Using {cache_dates}")

    try:
        production, demand = [
            scenario_rows(df, scenario, symbol) for df, symbol in zip(results, symbols)
        ]
        year = select_year(production, year)
        table = balance_by_region(production, demand, commodity, year)
        if commodity == "hydrogen":
            check_methanation_hydrogen(production, table, year)
        totals, unbalanced = balance_gap(table)
        print(totals)
        if unbalanced:
            print(
                f"WARNING: {commodity} production and consumption don't balance. "
                f"Do the caches hold the same run? ({cache_dates})"
            )
        fig, axes = plot_production_consumption_map(
            table, commodity, scenario, year, vmax, ctx.obj["plot_style_for_modules"]
        )
    except ValueError as e:
        raise click.ClickException(f"{e} ({cache_dates})") from e

    if filename is None:
        filename = f"{commodity}_map_{scenario}"
        if not scenario.endswith(str(year)):
            filename += f"_{year}"
    table.to_csv(Path(ctx.obj["path"]) / "analysis" / "output" / f"{filename}.csv")
    plot_style(
        fig,
        axes[0],
        filename + ("_dark" if ctx.obj["dark_style"] else ""),
        legend=False,
        figsize=MAP_FIGSIZE,
    )


@CLI.command()
@click.pass_context
@click.argument("scenario", type=str, required=False)
@click.argument("commodity", type=str, required=False, default="hydrogen")
def find_h2_synfuel_location(ctx, scenario: str, commodity: str, year: int = 2050):
    """For economy of scale scenarios"""

    # Get scenario result
    model = ctx.obj["Balmorel"]
    model_path = os.path.join(
        ctx.obj["path"], model.scname_to_scfolder[scenario], "model"
    )
    results = MainResults(
        "MainResults_%s.gdx" % scenario,
        paths=model_path,
        system_directory=ctx.obj["gams_system_directory"],
    )

    # Get geofile
    geofile, geofile_region_column = get_geofile(scenario, model_path)
    gf = gpd.read_file(geofile)
    gf.columns = ["Region", "geometry"]

    df = (
        results
        .get_result("G_CAP_YCRAF")
        .query(
            'Technology in ["ELECTROLYZER", "SYNFUELPRODUCER"] and Commodity in ["HYDROGEN", "SYNFUEL"]'
        )
        .merge(gf, on="Region")
        .pivot_table(
            index="Technology",
            columns="geometry",
            values="Value",
            aggfunc="sum",
            fill_value=0,
        )
    )

    fig, ax = ctx.invoke(
        map,
        commodity=commodity,
        scenario=scenario,
        year=year,
        geofile=geofile,
        geofile_region_column=geofile_region_column,
        no_pies=True,
    )

    print("Max. capacities:")
    print(df.max(axis=1))

    scaling = 20
    for region in df.columns:
        total_cap = df.loc[:, region].sum()
        if total_cap > 0:
            values = df.loc[:, region]
            coords = (region.centroid.x, region.centroid.y)
            add_pie_chart(ax, coords, values, total_cap / scaling)

    ax.axes.set_axis_off()
    fig.savefig(f"analysis/plots/{scenario}_{commodity}_synfuelmap.svg")


def add_pie_chart(ax, center, data, size=2, colors=None):
    """
    Add a single pie chart to existing axes at specified coordinates.

    Parameters:
    -----------
    ax : matplotlib axes
        The axes object with the map
    center : tuple
        (lon, lat) coordinates for pie chart center
    data : list/array
        Data values for pie segments (will be normalized)
    size : float
        Radius of pie chart in map coordinates
    colors : list
        Colors for each segment
    """
    if colors is None:
        colors = plt.cm.Set3.colors

    if size < 0.05:
        size = 0.05

    # Normalize data to fractions
    data = np.array(data)
    fracs = data / data.sum()

    # Calculate angles for each wedge
    angles = np.cumsum([0] + list(fracs * 360))

    # Draw each wedge
    for i, (start, end) in enumerate(zip(angles[:-1], angles[1:])):
        wedge = WedgePatch(
            center=center,
            r=size,
            theta1=start,
            theta2=end,
            facecolor=colors[i % len(colors)],
            edgecolor="white",
            linewidth=1.5,
        )
        ax.add_patch(wedge)

    return ax


@CLI.command()
@click.pass_context
@click.argument("cluster", type=str, required=True)
@click.argument("scenarios", type=str, required=False, default=None)
@click.argument("size", type=str, required=False, default="decentral")
def storage_profile(ctx, cluster: str, scenarios: str, size: str):
    """
    Get storage profiles
    """
    if scenarios == None:
        scenarios = ctx.obj["Balmorel"].scenarios
    else:
        scenarios = scenarios.replace(" ", "").split(",")

    if size == "decentral":
        size_type = "GNR_HS_HEAT_PIT_L-DEC_E-70_Y-2050"
    else:
        size_type = "GNR_HS_HEAT_PIT_L-CEN_E-70_Y-2050"

    sto = collect_storage_profiles(scenarios=scenarios)

    for scenario in scenarios:
        # geofile = load_geofile(scenario)

        # Find Brønderslev cluster
        # idx = polygon_with_point(geofile)
        # cluster = geofile.loc[idx, 'cluster_name'].iloc[0] # Will only be one cluster

        # Find the storage with the largest stored volume

        # Filter
        cluster_area = cluster + "_A"
        temp = {}
        for profile in ["charge", "discharge", "level"]:
            temp[profile] = sto[profile].query(
                'A == @cluster_area \
                and Technology == "inter" \
                and Commodity == "heat" \
                and Scenario == @scenario \
                and G == @size_type'
            )
            # and G == "GNR_HS_HEAT_PIT_L-CEN_E-70_Y-2050"'
            # and G == "GNR_HS_HEAT_PIT_L-DEC_E-70_Y-2050"'
            # if len(temp[profile].G.unique()) > 1:
            #     print(temp[profile].G.unique())
            #     raise ValueError('Several interseasonal technologies in cluster %s!'%cluster)

            temp[profile] = temp[profile].pivot_table(index=["S", "T"], values="Value")

        # Plot
        fig, ax1 = plt.subplots()
        ax2 = ax1.twinx()
        discharge_charge = temp["charge"] - temp["discharge"]
        # discharge_charge.Value.name = 'Char/Dischar'
        discharge_charge["Value"].plot(
            color="k",
            linestyle="--",
            linewidth=1,
            ax=ax1,
            label="Dischar/Char",
            legend=True,
        )
        temp["level"]["Value"].plot(color="r", ax=ax2, label="Volume", legend=True)
        ax1.set_ylabel("Charge (+) and Discharge (-) (MWh)")
        ax2.set_ylabel("Storage Volume (MWh)")
        ax2.legend(loc="upper right")
        fig.savefig(
            "%s/%s_storageprofile.pdf" % (ctx.obj["plot_path"], scenario),
            bbox_inches="tight",
        )


@CLI.command()
@click.pass_context
@click.argument("scenario", type=str, required=True)
@click.argument("commodity", type=str, required=False, default="heat")
@click.argument("cluster", type=str, required=False, default="all")
@click.argument("weather-year", type=int, required=False, default=2023)
@click.argument("freq", type=str, required=False, default="1M")
def sifnaios_profile(
    ctx, scenario: str, cluster: str, commodity: str, weather_year: int, freq: str
):
    """
    Make a plot like in Sifnaios et al. 2023
    """
    commodity = commodity.lower()

    if commodity == "heat":
        commodity_query = 'G in ["GNR_HS_HEAT_PIT_L-DEC_E-70_Y-2050", "GNR_HS_HEAT_PIT_L-CEN_E-70_Y-2050"]'
    elif commodity == "hydrogen":
        commodity_query = "G in ['GNR_H2S_H2-CAVERN_Y-2030', 'GNR_H2S_H2-CAVERN_Y-2040', 'GNR_H2S_H2-CAVERN_Y-2050']"
    else:
        raise ValueError('Choose commodity = "heat" or "hydrogen"!')

    sto = collect_storage_profiles(scenarios=[scenario])
    print(sto)

    model = ctx.obj["Balmorel"]
    model.collect_results()
    sto = symbol_to_df(model.results.db[scenario], "STORAGE_LEVEL")
    print(sto)

    # Make datetime index corresponding to S and T set
    time_ind = pd.Series(
        pd.date_range(
            "%d-01-01-00:00" % weather_year, "%d-12-31-23:00" % weather_year, freq="1h"
        )
    )

    # Get it in 52 weeks, i.e. 8736 hours
    idx = time_ind.dt.isocalendar().query("year == @weather_year").index
    time_ind = time_ind[idx]

    # Get corresponding S and T set
    S = ["S0%d" % i for i in range(1, 10)] + ["S%d" % i for i in range(10, 53)]
    T = (
        ["T00%d" % i for i in range(1, 10)]
        + ["T0%d" % i for i in range(10, 100)]
        + ["T%d" % i for i in range(100, 169)]
    )
    ST_ind = pd.MultiIndex.from_product((S, T))
    index = pd.DataFrame(index=ST_ind).reset_index()

    # Combine
    index = index.set_index(time_ind).reset_index()
    index.columns = ["time", "S", "T"]

    # Filter data
    if cluster.lower() == "all":
        df = (
            sto
            .query(
                'Technology == "inter" \
                    and Commodity == @commodity \
                    and Scenario == @scenario'
            )
            .query(commodity_query)
            .loc[:, ["S", "T", "result", "Value_ts-scaled"]]
        )
    else:
        cluster_area = cluster + "_A"
        df = (
            sto
            .query(
                'A == @cluster_area \
                    and Technology == "inter" \
                    and Commodity == @commodity \
                    and Scenario == @scenario'
            )
            .query(commodity_query)
            .loc[:, ["S", "T", "result", "Value_ts-scaled"]]
        )

    # Join time index to S,T set in results
    df = df.merge(index, on=["S", "T"], how="inner").pivot_table(
        index="time", columns=["result"], values="Value_ts-scaled", aggfunc="sum"
    )
    storage_content = df["level"].copy()

    dfr = df.resample(freq).sum()

    bar_width = pd.Timedelta(days=25)
    x = dfr.index
    lw = 0.75

    # Plot
    fig, ax = plt.subplots(figsize=(9, 5))
    if ctx.obj["dark_style"]:
        linecolor = "w"
    else:
        linecolor = "k"

    ax.bar(
        x=x,
        height=dfr["charge"],
        width=bar_width,
        label="Charge",
        lw=lw,
        edgecolor=linecolor,
    )
    ax.bar(
        x=x,
        height=-dfr["discharge"],
        width=bar_width,
        label="Discharge",
        lw=lw,
        edgecolor=linecolor,
    )
    ax.set_ylabel("Heat [MWh]")

    # Hide the right and top spines
    ax.spines["right"].set_visible(False)
    ax.spines["top"].set_visible(False)

    # Plot energy content
    ax.plot(
        storage_content.index + pd.Timedelta(weeks=2),
        storage_content,
        c=linecolor,
        linestyle="--",
        label="Energy content",
    )

    # Format x-ticks and set x-limit
    ax.set_xticks(pd.date_range(index["time"].iloc[0], freq=freq, periods=15))
    ax.xaxis.set_major_formatter(DateFormatter("%b"))
    ax.set_xlim(index["time"].iloc[0], index["time"].iloc[-1] + pd.Timedelta(weeks=2))
    ax.set_xlabel("")

    ax.legend(
        loc="lower center",
        ncol=3,
        frameon=False,
        handleheight=0.5,
        handlelength=1.5,
        bbox_to_anchor=[0.5, 1.03],
    )
    # ax.set_ylim(-2500, 6000)

    ax.axhline(0, c=linecolor, lw=0.35)

    fig, ax = plot_style(
        fig,
        ax,
        "%s_sifstoprofile" % (scenario + "_" + cluster + "_" + commodity),
        legend=False,
    )
    # fig.savefig(os.path.join(ctx.obj['plot_path'], ))


@CLI.command()
@click.pass_context
@click.argument("scenario", type=str, required=True)
# @click.argument('vre', type=str, required=True)
def vre_seas_prod(ctx, scenario: str):
    """Plot the seasonal production of wind or solar"""
    model = ctx.obj["Balmorel"]
    model.collect_results()
    df = symbol_to_df(model.results.db[scenario], "PRO_YCRAGFST")

    # if vre.lower() == 'wind':
    #     query_string = 'Technology == "WIND-OFF" or Technology == "WIND-ON"'
    # elif vre.lower() == 'solar':
    #     query_string = 'Technology == "SOLAR-PV"'
    # else:
    #     raise ValueError("vre must be either 'wind' or 'solar'!")

    query_string = 'Technology == "WIND-OFF" or Technology == "WIND-ON" or Technology == "SOLAR-PV"'

    fig, ax = plt.subplots(figsize=(9, 5))
    (
        df
        .query(query_string)
        .pivot_table(
            index="Season", columns="Technology", values="Value", aggfunc="sum"
        )
        .plot(kind="area", stacked=True, ax=ax, color=balmorel_colours)
    )
    ax.set_ylabel("VRE Electricity Production [MWh]")
    ax.legend(loc="lower center", ncol=3, bbox_to_anchor=(0.5, 1.03))
    plot_style(fig, ax, "vre_seasonal_availability_plot_%s" % scenario, legend=False)


@CLI.command()
@click.pass_context
@click.argument("scenario", type=str, required=True)
@click.argument("symbol", type=str, required=True)
def allendofmodel(ctx, scenario: str, symbol: str):
    """
    Get and print a symbol from all_endofmodel as a dataframe
    """

    # Load all_endofmodel for the specified scenario
    ws = GamsWorkspace(system_directory=ctx.obj["gams_system_directory"])
    db = ws.add_database_from_gdx(
        os.path.abspath(
            os.path.join(ctx.obj["path"], scenario, "model", "all_endofmodel.gdx")
        )
    )

    # Get symbol
    df = symbol_to_df(db, symbol)

    print(df)

    return df


@CLI.command()
@click.pass_context
@click.argument("symbol", type=str, required=True)
@click.argument("pars", required=True)
@click.option("--diff", is_flag=True, required=False, help="Show difference or not?")
def get(ctx, symbol: str, pars, diff: bool):
    """
    Get a certain symbol and show the values as a table.
    This function retrieves results for a specified symbol from a Balmorel model context,
    applies optional filters, and generates both absolute and relative difference tables.
    The results are then saved as HTML files with conditional formatting.

    Parameters:
    ctx (object): The context object containing the Balmorel model.
    symbol (str): The symbol to retrieve results for.
    pars (list): The parameters to use for pivoting the table.
    filters (str): The filters to apply to the results, specified as a query string.
    Returns:
    None
    """
    filters = ctx.obj["filters"]

    model = ctx.obj["Balmorel"]
    model.collect_results()

    df = model.results.get_result(symbol)
    if type(filters) == str:
        df = df.query(filters).pivot_table(
            index="Scenario", columns=pars, values="Value", aggfunc="sum"
        )
    else:
        df = df.pivot_table(
            index="Scenario", columns=pars, values="Value", aggfunc="sum"
        )

    # Some HTML formatting
    cell_format = {"selector": "td", "props": [("text-align", "right")]}

    if diff:
        # Make absolute and relative difference calculations
        df_abs = df - df.loc["base", :]
        df_rel = (df - df.loc["base", :]) / df.loc["base", :] * 100

        print(df_rel.to_string())

        # Loop through both absolute and relative difference dataframes
        for df_name in ["df_abs", "df_rel"]:
            df = eval(df_name)
            df_styled = df.style.format(precision=1).set_table_styles([
                cell_format
            ])  # Precision and general formatting

            # Style each column, so zero is white (with cmap RdBu reversed, higher values become red and lower blue)
            for col in df.columns:
                max_abs = df[col].abs().max()
                df_styled = df_styled.background_gradient(
                    cmap="RdBu_r", subset=[col], vmin=-max_abs, vmax=max_abs
                )

            html = df_styled.to_html()
            with open("analysis/output/%s_output.html" % df_name, "w") as f:
                f.write(
                    transform(html)
                )  # Use transform to get inline styling, which is supported by Obsidian's markdown
    else:
        print(df.to_string())
        # Precision and general formatting
        html = (
            df.style
            .format(precision=1)
            .set_table_styles([cell_format])
            .background_gradient(cmap="RdYlGn_r")
            .to_html()
        )
        with open("analysis/output/df_tot_output.html", "w") as f:
            f.write(
                transform(html)
            )  # Use transform to get inline styling, which is supported by Obsidian's markdown


@CLI.command()
@click.pass_context
@click.argument("scenario", type=str, required=True)
@click.option(
    "--nth-max",
    type=int,
    required=False,
    default=1,
    help="Which nth maximum backup production to interpret as required backup capacity, default is 1.",
)
def adequacy(ctx, scenario: str, nth_max: int):
    "Quantify the adequacy in terms of LOLE (h) and energy not supplied (TWh)"

    # Find path to scenario
    model = ctx.obj["Balmorel"]
    model_path = os.path.join(
        ctx.obj["path"], model.scname_to_scfolder[scenario], "model"
    )

    # Get mainresults files
    res = MainResults(
        "MainResults_%s.gdx" % scenario,
        paths=model_path,
        system_directory=ctx.obj["gams_system_directory"],
    )

    # Get backup production
    df = res.get_result("PRO_YCRAGFST").query(
        'Scenario == @scenario and Generation.str.contains("BACKUP")'
    )

    # Get backup 'capacity' based on the nth maximum production from BACKUP units (nth_max = 1 => No inadequacy, nth_max = 3 => LOLE = 3 h, perhaps)
    if nth_max == -1:
        cap = df.pivot_table(
            index=["Region"], columns=["Commodity"], values="Value", aggfunc="max"
        )
    else:
        cap = (
            df
            .groupby(["Region", "Commodity"])["Value"]
            .apply(lambda x: x.nlargest(nth_max).iloc[-1])  # Selects N'th max
            .unstack()  # Reshapes the data into a table
        )
    cap.to_csv(
        "analysis/output/%s_backcapN%d.csv" % (scenario.replace("_operun", ""), nth_max)
    )

    # Get energy not served
    ENS = df.pivot_table(
        index=["Season", "Time", "Region"],
        columns="Commodity",
        values="Value",
        aggfunc="sum",
    )
    ENS.to_csv("analysis/output/%s_hourlybackup.csv" % scenario)

    LOLE = ENS.pivot_table(index="Region", aggfunc="count")
    LOLE.columns = pd.MultiIndex.from_product((["LOLE (h)"], LOLE.columns))
    ENS = ENS.pivot_table(index="Region", aggfunc="sum") / 1e6
    ENS.columns = pd.MultiIndex.from_product((["ENS (TWh)"], ENS.columns))

    df_out = ENS.join(LOLE).fillna(
        0
    )  # Fill NaNs with zero, as it means no backup was used

    df_out.to_csv(f"analysis/output/{scenario}_adeq.csv")


@CLI.command()
@click.pass_context
@click.option(
    "--aggfunc",
    type=str,
    default="sum",
    required=False,
    help="Regional aggregation function for analysing continental results (e.g.: sum, mean, max)",
)
def adequacy_table(ctx, aggfunc: str):
    filters = ctx.obj["filters"]
    collect_adequacy_results()
    df_lole_ens = pd.read_csv("analysis/output/adeq_collected.csv")
    df_backcap = pd.read_csv("analysis/output/backcap_collected.csv")

    if filters != "":
        df_lole_ens = df_lole_ens.query(filters)
        df_backcap = df_backcap.query(filters)

    unique_scenarios = list(df_lole_ens.Scenario.unique())
    print(
        f"{len(unique_scenarios)} unique scenarios:\n",
        "\n" + "\n".join(unique_scenarios),
    )

    df_lole_ens = format_lole_ens_adequacy_results(df_lole_ens)
    df_backcap = format_backcap_adequacy_results(df_backcap)

    print("-" * 80, "\nLOLE and ENS for each region:", "\n" + "-" * 80)
    print(df_lole_ens.round())
    print("-" * 80, f"\nLOLE and ENS {aggfunc} across regions:", "\n" + "-" * 80)
    print(
        df_lole_ens.pivot_table(
            index=["ShortSC", "Resolution", "Runtype", "Year", "Commodity"],
            aggfunc=aggfunc,
        ).round()
    )
    print("-" * 80)

    print("-" * 80, "\nBackup capacity for each region:", "\n" + "-" * 80)
    print(df_backcap.round())
    print("-" * 80, f"\nBackup capacity {aggfunc} across regions:", "\n" + "-" * 80)
    print(
        df_backcap.pivot_table(
            index=["ShortSC", "Resolution", "Runtype", "Year", "Commodity"],
            aggfunc=aggfunc,
        ).round()
    )
    print("-" * 80)


@CLI.command()
@click.pass_context
@click.argument("scenario", type=str, required=True)
def ptes_and_adequacy(ctx, scenario: str):
    "Relate LOLE (h) to PTES share of exogenous heat demand"

    # Find path to scenario
    model = ctx.obj["Balmorel"]
    model_path = os.path.join(
        ctx.obj["path"], model.scname_to_scfolder[scenario], "model"
    )

    # Get mainresults files
    res = MainResults(
        "MainResults_%s.gdx" % scenario,
        paths=model_path,
        system_directory=ctx.obj["gams_system_directory"],
    )

    # Get PTES areas
    df = res.get_result("G_STO_YCRAF").query(
        'Technology == "INTERSEASONAL-HEAT-STORAGE"'
    )
    ptes_caps = df.pivot_table(
        index="Area", columns="Generation", values="Value", aggfunc="sum"
    )

    # Get heat demand
    ptes_areas = ptes_caps.index.to_list()
    heat_dem = (
        res
        .get_result("H_DEMAND_YCRA")
        .query('Category == "EXOGENOUS"')
        .pivot_table(index="Area", values="Value", aggfunc=lambda x: np.sum(x) * 1e3)
        .rename(columns={"Value": "exo_heat_dem_GWh"})
    )
    ptes_caps = ptes_caps.join(heat_dem, how="outer")
    ptes_caps["storage_share"] = (
        ptes_caps[ptes_caps.columns[:-1]].sum(axis=1) / ptes_caps["exo_heat_dem_GWh"]
    )
    ptes_caps["storage_cap"] = ptes_caps[ptes_caps.columns[:-1]].sum(axis=1)
    inf = np.inf
    idx = ptes_caps.eval("storage_share == @inf")
    ptes_caps.loc[idx, "storage_share"] = 0

    # Get backup production
    df = res.get_result("PRO_YCRAGFST").query(
        'Scenario == @scenario and Generation.str.contains("BACKUP") and Commodity == "HEAT"'
    )

    # Get energy not served
    ENS = df.pivot_table(
        index=["Season", "Time"], columns="Area", values="Value", aggfunc="sum"
    )

    df_out = pd.DataFrame({"ENS_TWh": ENS.sum() / 1e6, "LOLE_h": ENS.count()})

    ptes_caps = ptes_caps.join(df_out, how="outer").fillna(0)
    ptes_caps.to_csv("analysis/output/%s_ptes_caps.csv" % scenario)


@CLI.command()
@click.option(
    "--filter",
    type=str,
    default="*",
    help="Search string for selecting $filter_ptes_caps files",
)
def plot_ptes_adequacy_relation(filter):
    path = Path("analysis/output")
    files = [file.name for file in path.glob(filter + "_ptes_caps.csv")]

    df = pd.DataFrame()
    for file in files:
        temp = pd.read_csv(str(path.joinpath(file)))
        temp["Scenario"] = file.replace("_ptes_caps.csv", "")
        df = pd.concat((df, temp))

    fig, ax = plt.subplots()
    pt = df.pivot_table(
        index=["Scenario", "Area"], values=["LOLE_h", "storage_cap"], aggfunc="sum"
    )
    for i, scenario in enumerate(df.Scenario.unique()):
        color = next(color_cycle)
        marker = next(marker_cycle)
        pt.query("Scenario == @scenario").plot(
            ax=ax,
            kind="scatter",
            x="storage_cap",
            y="LOLE_h",
            marker=marker,
            color=color,
            alpha=0.3,
            label=scenario,
            legend=True,
        )
    ax.legend(bbox_to_anchor=(1.1, 0.5), loc="center left")
    fig.savefig("analysis/plots/ptes_and_adequacy.png")


@CLI.command()
@click.pass_context
@click.argument("scenarios", type=str, required=True)
def RA_Plot(ctx, scenarios: str):
    "Plot LOLE and ENS"

    scenarios = scenarios.replace(" ", "").split(",")

    for scenario in scenarios:
        if "df" not in locals():
            df = pd.read_csv("analysis/output/%s_adeq.csv" % scenario)
            df["Scenario"] = scenario
        else:
            temp = pd.read_csv("analysis/output/%s_adeq.csv" % scenario)
            temp["Scenario"] = scenario
            df = pd.concat((df, temp), ignore_index=True)

    # Plot
    fig, ax = plt.subplots()
    ax2 = ax.twinx()

    df = sort_scenarios(df)
    df = df.pivot_table(
        index="Scenario",
        values=["ENS_TWh", "LOLE_h"],
        columns="Commodity",
        aggfunc="sum",
    )

    df["ENS_TWh"].plot(ax=ax, kind="bar", stacked=True, color=balmorel_colours)
    for commodity in df.LOLE_h.columns:
        ax2.plot(
            df.index,
            df.LOLE_h[commodity],
            linestyle="none",
            marker="o",
            markeredgecolor="k",
            color=balmorel_colours[commodity],
            label=f"LOLE {commodity}",
        )

    ax2.set_ylabel("LOLE (h)")
    ax2.set_ylim((0, df.LOLE_h.max().max() * 1.1))
    ax.set_ylabel("Energy Not Served (TWh)")

    plot_style(fig, ax, "RA-plot", legend_pos="up")


@CLI.command()
@click.pass_context
@click.option(
    "--drop-missing",
    is_flag=True,
    help="Rebuild even if a pickle holds scenarios without a MainResults file here, which removes them from it",
)
def rebuild_pickles(ctx, drop_missing: bool):
    """
    Collect every symbol that has a pickle in analysis/files again

    Same as running each of their commands with --overwrite, without the plots.
    Stops before changing anything if a pickle holds scenarios that have no
    MainResults file under --path, e.g. on a machine with only some of the results,
    or if two folders hold the same scenario, e.g. a leftover Year copy.
    """
    files = sorted((Path(ctx.obj["path"]) / "analysis" / "files").glob("*.pkl"))
    if not files:
        raise click.ClickException("No pickles in analysis/files to rebuild")

    names = list(ctx.obj["Balmorel"].scenario_names)
    located = set(names)
    duplicates = sorted(name for name in located if names.count(name) > 1)
    if duplicates:
        raise click.ClickException(
            "Two folders hold results of the same scenario, which would be counted twice: "
            f"{', '.join(duplicates)}. Nothing was changed."
        )
    missing = {
        file.name: sorted(set(pd.read_pickle(file)["Scenario"].unique()) - located)
        for file in files
    }
    missing = {name: scenarios for name, scenarios in missing.items() if scenarios}
    if missing and not drop_missing:
        raise click.ClickException(
            "These pickles hold scenarios without a MainResults file here, and would lose them:\n"
            + "\n".join(
                f"  {name}: {len(scenarios)}, e.g. {', '.join(scenarios[:5])}"
                for name, scenarios in missing.items()
            )
            + "\nNothing was changed. Run this where all the results are, or add --drop-missing."
        )

    ctx.obj["overwrite"] = True
    for file in files:
        collect_results(file.stem)
    print(f"Rebuilt {len(files)} pickles from {len(located)} scenarios")


@CLI.command()
@click.pass_context
@click.argument("symbol", type=str, required=True)
@click.argument("index", type=str, required=True)
@click.argument("columns", type=str, required=True)
@click.option(
    "--filename",
    type=str,
    default="bar_chart_output.png",
    required=False,
    help="Name of outputted bar chart",
)
def bar_chart(ctx, symbol: str, index: str, columns: str, filename: str):
    """
    Generates a bar chart from the specified scenarios and symbol.
    This function retrieves data from the specified scenarios, processes it, and generates a bar chart
    based on the provided symbol, index, and columns. The resulting chart is saved as 'bar_chart_output.png'
    by default.

    Args:
        scenarios (str): A comma-separated string of scenario names.
        symbol (str): The symbol to retrieve data for.
        index (str): The index or indices to use for the pivot table.
        columns (str): The columns to use for the pivot table.
    """

    # Find scenarios
    df = collect_results(symbol)

    # Get symbol
    fig, ax = plt.subplots()

    # Apply filters
    filters = ctx.obj["filters"]
    if filters != None:
        df = df.query(filters)

    df = df.pivot_table(
        index=index.replace(" ", "").split(","),
        columns=columns.replace(" ", "").split(","),
        values="Value",
        aggfunc="sum",
    )
    try:
        df.plot(kind="bar", stacked=True, ax=ax, color=balmorel_colours)
    except KeyError:
        df.plot(kind="bar", stacked=True, ax=ax)

    ax.legend(bbox_to_anchor=(1.01, 0.5), loc="center left")

    fig.savefig(f"analysis/plots/{filename}", bbox_inches="tight")


@CLI.command()
@click.pass_context
@click.argument('scenario_search_string', type=str)
@click.option(
    "--filename",
    type=str,
    default="transmission",
    required=False,
    help="Name of the transmission plot",
)
def transmission(ctx, scenario_search_string, filename):

    df = collect_results('X_CAP_YCR')
    fig, axes = explore_transmission(df, scenario_search_string)
    fig.savefig(
        f"analysis/plots/{filename}{ctx.obj['plot_ext']}",
        bbox_inches="tight",
        transparent=True
    )

# %% ------------------------------- ###
# 2. Utils             ###
# ------------------------------- ###


def get_geofile(scenario, model_path):
    if re.match(r"N\d*M\d*", scenario):
        geofile = model_path.replace(
            "model", "data"
        ) + "/DE_%dcluster_geofile_2nd-order.gpkg" % (
            int(re.findall(r"M\d+", scenario)[0].lstrip("M"))
        )
        geofile_region_column = "cluster_name"
    elif re.match(r"N\d*", scenario):
        geofile = "analysis/geofiles/DE-DH-WNDFLH-SOLEFLH_%dcluster_geofile.gpkg" % (
            int(re.findall(r"N\d+", scenario)[0].lstrip("N"))
        )
        geofile_region_column = "cluster_name"
    else:
        geofile = "analysis/geofiles/municipalities.gpkg"
        geofile_region_column = "Name"

    return geofile, geofile_region_column


def sort_scenarios(df: pd.DataFrame):
    "Will sort scenarios, so e.g. N2 comes before N10"

    df["Scenario"] = pd.Categorical(
        df["Scenario"],
        categories=sorted(
            df["Scenario"].unique(),
            key=lambda x: (
                int(re.findall(r"N\d+", x)[0][1:])
                if re.findall(r"N\d+", x)
                else float("inf")
            ),
        ),
    )

    return df


@click.pass_context
def plot_style(
    ctx,
    fig: plt.figure,
    ax: plt.axes,
    name: str,
    legend: bool = True,
    legend_pos: str = "right",
    figsize: tuple = (7, 4),
):
    fig.set_size_inches(figsize)
    ax.set_facecolor(ctx.obj["fc"])

    if legend and legend_pos == "up":
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1), ncol=3)
    elif legend and legend_pos == "right":
        ax.legend(loc="center left", bbox_to_anchor=(1, 0.5), ncol=1)

    fig.savefig(
        ctx.obj["plot_path"] / (name + ctx.obj["plot_ext"]),
        bbox_inches="tight",
        transparent=True,
    )

    return fig, ax


@click.pass_context
def collect_storage_profiles(ctx, scenarios: list):
    abspath = os.path.abspath(ctx.obj["path"])
    file_path = os.path.join(abspath, "analysis", "files", "storage_profiles.pkl")
    if os.path.exists(file_path) and not (ctx.obj["overwrite"]):
        print("Result file already exists, loading storage profiles..")
        file_exists = True
        with open(file_path, "rb") as f:
            sto = pickle.load(f)

        # Check if scenarios in file
        scenario_in_existing_file = True
        scenarios_not_in_file = []
        for scenario in scenarios:
            if not (np.any(sto.Scenario.str.contains(scenario))):
                scenarios_not_in_file.append(scenario)
                scenario_in_existing_file = False
                print(
                    "Could not find %s in existing storage profile files.." % scenario
                )
    else:
        file_exists = False
        scenario_in_existing_file = False

    if not (scenario_in_existing_file):
        print("\nCollecting storage results to storage profiles..\n")

        # New dataframe or append to existing
        if not (file_exists):
            # If there is no file, append to these empty dataframes
            sto = pd.DataFrame()
        else:
            # In this case, the file existed, but the following scenarios were missing, so we append
            scenarios = scenarios_not_in_file

        # Find paths
        m = ctx.obj["Balmorel"]

        for scenario in scenarios:
            for storage_type in ["inter", "intra"]:
                for carrier in ["electricity", "heat", "hydrogen"]:
                    if storage_type == "inter" and (carrier == "electricity"):
                        continue

                    if carrier == "hydrogen":
                        storage_type = "h2-storage"

                    storage_results = get_storage_profiles(
                        os.path.join(
                            abspath,
                            m.scname_to_scfolder[scenario],
                            "model",
                            "all_endofmodel.gdx",
                        ),
                        carrier,
                        storage_type,
                    )

                    storage_results["Scenario"] = scenario
                    storage_results["Technology"] = storage_type
                    storage_results["Commodity"] = carrier
                    sto = pd.concat((sto, storage_results))

        file_folder_path = os.path.join(abspath, "analysis", "files")
        if not (os.path.exists(file_folder_path)):
            os.mkdir(file_folder_path)

        with open(file_path, "wb") as f:
            pickle.dump(sto, f)

    return sto


@click.pass_context
def collect_results(ctx, symbol: str):
    abspath = os.path.abspath(ctx.obj["path"])
    file_path = os.path.join(abspath, "analysis", "files", f"{symbol}.pkl")
    if os.path.exists(file_path) and not (ctx.obj["overwrite"]):
        print("Result file already exists, loading %s.." % file_path)
        with open(file_path, "rb") as f:
            df = pickle.load(f)

    else:
        print("\nCollecting results to %s..\n" % file_path, flush=True)
        m = ctx.obj["Balmorel"]
        # Reuse results already collected in this process: every
        # collect_results() opens one GAMS database (and one file handle) per
        # MainResults*.gdx, and the old set stays open until the new one is
        # built - two symbols in one command (e.g. `cap`'s generation +
        # storage) doubled that and hit the 1024 open-file limit.
        if getattr(m, "results", None) is None:
            m.collect_results(suffix_naming_only=True)

        df = m.results.get_result(symbol)

        file_folder_path = os.path.join(abspath, "analysis", "files")
        if not (os.path.exists(file_folder_path)):
            os.mkdir(file_folder_path)

        with open(file_path, "wb") as f:
            pickle.dump(df, f)

    return df


@click.pass_context
def load_geofile(scenario: str, cluster_params: str = "DE, DH, WNDFLH, SOLEFLH"):
    """
    Get the geofile for the scenario
    """

    cluster_params = "-".join(cluster_params.replace(" ", "").split(","))

    if "N" in scenario:
        geofile = gpd.read_file(
            "analysis/geofiles/%s_%dcluster_geofile.gpkg"
            % (cluster_params, int(scenario.replace("N", "")))
        )
    else:
        geofile = gpd.read_file("analysis/geofiles/gadm36_DNK_2.shp")
        name_column = "NAME_2"
        geofile[name_column] = (
            geofile[name_column]
            .str.replace("Æ", "Ae")
            .str.replace("Ø", "Oe")
            .str.replace("Å", "Aa")
            .str.replace("æ", "ae")
            .str.replace("ø", "oe")
            .str.replace("å", "aa")
        )
        geofile.columns = pd.Series(geofile.columns).str.replace(
            "NAME_2", "cluster_name"
        )

    return geofile


@CLI.command()
@click.pass_context
@click.option(
    "--scenarios",
    type=str,
    default="",
    help="Comma-separated scenarios to get resolution from, empty (meaning all) by default",
)
def get_ts_res(ctx, scenarios):
    """Get temporal resolution from all or chosen scenarios"""

    if scenarios != "":
        scenarios = scenarios.replace(" ", "").split(",")

    model = ctx.obj["Balmorel"]
    model.collect_results(suffix_naming_only=True)
    df = model.results.get_result("EL_PRICE_YCRST")

    for scenario in df.Scenario.unique():
        print("\n\n", scenario)
        print(list(df.query("Scenario == @scenario").Season.unique()))
        print(list(df.query("Scenario == @scenario").Time.unique()))


# 3. Main
if __name__ == "__main__":
    CLI()
