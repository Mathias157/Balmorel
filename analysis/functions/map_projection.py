"""
Map Projection

Moves a finished pybalmorel transmission map (plot_map) to the projection and
frame of the production and consumption maps (GREAT docs/adr/0111), and removes
its border. plot_map has no option for either: it draws lon/lat directly as
x/y, which stretches the Nordic regions.

Only positions change. Line widths, pie sizes and colours stay as plot_map drew
them.

Created on 17.12.2026
@author: Mathias Berg Rosendal
         PostDoc at DTU Management (Energy Economics & Modelling)
"""
# ------------------------------- #
#        0. Script Settings       #
# ------------------------------- #

import geopandas as gpd
import numpy as np
from cartopy.feature import ShapelyFeature
from cartopy.mpl.feature_artist import FeatureArtist
from matplotlib.collections import PathCollection
from matplotlib.legend import Legend
from matplotlib.patches import FancyArrowPatch, Wedge
from matplotlib.text import Annotation
from pyproj import Transformer

from functions.production_consumption_map import AROUND_EUROPE, EQUAL_AREA, FRAME

LON_LAT = 4326
ARROW_STEP = 0.001  # plot_map's arrows go from 0.5 to 0.501 of the way along their line

# ------------------------------- #
#          1. Functions           #
# ------------------------------- #


def remove_border(ax) -> None:
    """Removes the four lines plot_map draws along the axes limits, and the
    axes frame. Call it before the limits change."""
    for line in list(ax.lines):
        x, y = np.asarray(line.get_xdata()), np.asarray(line.get_ydata())
        if any((x == limit).all() for limit in ax.get_xlim()) or any((y == limit).all() for limit in ax.get_ylim()):
            line.remove()
    ax.set_axis_off()


def points_per_unit(ax) -> float:
    """Length on the page of one x unit, after the axes are fitted to their aspect."""
    ax.apply_aspect()
    (x0, _), (x1, _) = ax.transData.transform([(0, 0), (1, 0)])
    return x1 - x0


def project_regions(ax) -> None:
    """Swaps the shapes inside the existing artists, so the regions stay below
    the lines and pies."""
    for artist in ax.get_children():
        if isinstance(artist, FeatureArtist):
            shapes = gpd.GeoSeries(list(artist._feature.geometries()), crs=LON_LAT).make_valid()
            shapes = shapes.clip(AROUND_EUROPE).to_crs(EQUAL_AREA).clip(FRAME)
            # The axes' own projection as crs means: use these coordinates as they are
            artist._feature = ShapelyFeature(shapes, ax.projection)


def stack_legends(ax) -> None:
    """Puts the pie sizes in two columns instead of four, which would cover
    northern Scandinavia in FRAME, and the other legends below them."""
    legends = [child for child in ax.get_children() if isinstance(child, Legend)]
    pies = next((legend for legend in legends if isinstance(legend.legend_handles[0], PathCollection)), None)
    if pies is None:
        return

    below = sorted((legend for legend in legends if legend is not pies),
                   key=lambda legend: -legend.get_window_extent().y1)
    # Legends are spaced by their text, which is smaller than the largest circle
    font = 12
    circle = max(handle.get_sizes().max() for handle in pies.legend_handles) ** 0.5  # points, the diameter
    above = Legend(ax, pies.legend_handles, [text.get_text() for text in pies.get_texts()], ncols=2, scatterpoints=1,
                   labelspacing=max(circle / font - 1, 0.5), loc="upper left", bbox_to_anchor=(0, 0.99),
                   frameon=False, fontsize=font)
    pies.remove()
    ax.add_artist(above)
    gap = max(circle - font, 0) / 2 * ax.figure.dpi / 72  # pixels
    for legend in below:
        bottom = above.get_window_extent().y0 - gap
        legend.set_bbox_to_anchor((0, ax.transAxes.inverted().transform((0, bottom))[1]), transform=ax.transAxes)
        above, gap = legend, 0


def use_equal_area(fig, ax) -> None:
    """Moves everything on a lon/lat plot_map to EQUAL_AREA, cut to FRAME."""
    transformer = Transformer.from_crs(LON_LAT, EQUAL_AREA, always_xy=True)

    def project(points) -> np.ndarray:
        lon, lat = np.asarray(points, dtype=float).T
        return np.column_stack(transformer.transform(lon, lat))

    old_scale, old_box = points_per_unit(ax), ax.get_position()
    west, south, east, north = FRAME.bounds

    project_regions(ax)
    ax.set_xlim(west, east)
    ax.set_ylim(south, north)
    shrink = old_scale / points_per_unit(ax)
    new_box = ax.get_position()

    for line in ax.lines:
        line.set_data(*project(line.get_xydata()).T)

    for patch in ax.patches:
        if isinstance(patch, Wedge):
            patch.set_center(project([patch.center])[0])
            patch.set_radius(patch.r * shrink)
        elif isinstance(patch, FancyArrowPatch):
            # A line that is straight in lon/lat bends when projected, so the
            # arrow's middle is found from the ends of its line
            start, end = np.asarray(patch._posA_posB, dtype=float)
            half = (end - start) / ARROW_STEP / 2
            a, b = project([start - half, start + half])
            patch.set_positions((a + b) / 2, (a + b) / 2 + ARROW_STEP * (b - a))

    for text in ax.texts:
        if isinstance(text, Annotation):
            text.xy = tuple(project([text.xy])[0])

    stack_legends(ax)

    # The colourbars keep their distance to the map's sides
    for cax in fig.axes:
        if cax is not ax:
            box = cax.get_position()
            on_left = box.x0 < old_box.x0
            shift = new_box.x0 - old_box.x0 if on_left else new_box.x1 - old_box.x1
            cax.set_position([box.x0 + shift, new_box.y0 + 0.01, box.width, new_box.height - 0.02])
