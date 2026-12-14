"""
Exploring Transmission Results

What are the impacts on transmission investments?
Can we say that integration of flexibility option X lead to an Y lower need for transmission capacity?

Created on 14.12.2026
@author: Mathias Berg Rosendal
         PostDoc at DTU Management (Energy Economics & Modelling)
"""
# ------------------------------- #
#        0. Script Settings       #
# ------------------------------- #

import click
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sys
from pathlib import Path
import re
import cmcrameri.cm as cmc
from .__init__ import _scenarios_sorted

SCENARIO_SUFFIX_RE = re.compile(r"_(?:F|R)\d{4}$")

# ------------------------------- #
#          1. Functions           #
# ------------------------------- #


# ------------------------------- #
#            2. Main              #
# ------------------------------- #

def explore_transmission(df: pd.DataFrame, scenario_contains: str, clean: bool = True):

    # Filter
    df=df.query(f'Scenario.str.contains("{scenario_contains}")')

    # Sorting
    scenarios_sorted, _ = _scenarios_sorted(df)
    totals = df.pivot_table(index='Scenario', values='Value', columns='To', aggfunc=lambda x: np.sum(x)/2, fill_value=0)
    totals = totals.loc[scenarios_sorted]

    if clean:
        totals.index = [SCENARIO_SUFFIX_RE.sub("", s) for s in totals.index]

    # Plotting
    COLORS = [cmc.batlow(i) for i in np.linspace(0, 2, len(totals))]

    plt.style.use("dark_background")
    fig, axes = plt.subplots(figsize=(15, 5))
    totals.plot(kind='bar', color=COLORS, ax=axes, width=0.6, legend=False, stacked=True)

    x = np.arange(len(totals.index))
    axes.set_facecolor('none')
    axes.set_xticks(x)
    axes.set_xticklabels(totals.index, rotation=90, ha="center")
    axes.set_ylabel('Transmission Capacity [GW]')
    axes.set_xlabel('')

    # # find mean scenario
    # axes.hlines(totals.sum(axis=1)[['NPYHSN', 'EVNFEN']].mean(), 0, 100, linestyle='--', color='k') # average of NPYHSN and max scenario
    # # find median of scenarios not TPN
    # median = totals.loc[~totals.index.str.contains("TPN")].sum(axis=1).median()
    # print(totals.sum(axis=1)[totals.sum(axis=1) == median])
    # print(totals.loc[totals.index.str.contains("TPN")].sum(axis=1))

    axes.legend(ncols=13, loc='center', bbox_to_anchor=(.5, 1.15))

    return fig, axes


def main():
    pass


if __name__ == "__main__":
    main()
