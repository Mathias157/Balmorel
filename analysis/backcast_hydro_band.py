"""How much a rolling run used the hydro hand-off band (docs/adr/0006).

Reads VHYRS_SLDN, the energy by which a week starts below the full-year
run's reservoir level, from the rolling run's all_endofmodel.gdx (it is not
in MainResults). Prints, per area and in total: the weeks that used the
band, the largest and the summed shortfall, and the band's limit.

The summed shortfall counts the same water again for every week it stays
outstanding. The year's hydro energy is unchanged either way, since the last
week ends at the full-year run's level.

Run from the repo root (GAMS_SYSTEM_DIR comes from .env):
    pixi run python analysis/backcast_hydro_band.py backcast/model/all_endofmodel.gdx
"""

import click
import gams.transfer as gt
import pandas as pd
from decouple import config


@click.command()
@click.argument("gdx", type=click.Path(exists=True, dir_okay=False))
@click.option("--min-gwh", default=0.001, show_default=True,
              help="Smallest shortfall (GWh) counted as using the band")
def main(gdx, min_gwh):
    container = gt.Container(system_directory=config("GAMS_SYSTEM_DIR", None))
    try:
        container.read(gdx, symbols=["VHYRS_SLDN"])
    except Exception as error:  # gams.transfer raises on a symbol the GDX doesn't have
        raise click.UsageError(f"No VHYRS_SLDN in {gdx}: was the run made with HYRSBB123BAND yes? ({error})")
    records = container["VHYRS_SLDN"].records
    if records is None or records.empty:
        print("VHYRS_SLDN is empty: the band was never used")
        return

    records = records.rename(columns={records.columns[1]: "Area", records.columns[2]: "Week"})
    records = records.assign(level=records.level / 1e3, upper=records.upper / 1e3)  # GWh
    used = records[records.level > min_gwh]
    per_area = used.groupby("Area", observed=True).agg(
        weeks=("Week", "nunique"), max_gwh=("level", "max"), sum_gwh=("level", "sum")
    )
    per_area["band_gwh"] = records.groupby("Area", observed=True).upper.max().reindex(per_area.index)
    per_area["weeks_at_limit"] = (
        used[used.level >= used.upper - 1e-6].groupby("Area", observed=True).size()
        .reindex(per_area.index, fill_value=0)
    )

    with pd.option_context("display.width", 200, "display.max_rows", None):
        print(per_area.sort_values("sum_gwh", ascending=False).round(2))
    print(
        f"\nTotal: {len(used)} area-weeks used the band, largest {used.level.max():.2f} GWh, "
        f"summed {used.level.sum() / 1e3:.3f} TWh; band over all areas "
        f"{records.groupby('Area', observed=True).upper.max().sum() / 1e3:.3f} TWh"
    )


if __name__ == "__main__":
    main()
