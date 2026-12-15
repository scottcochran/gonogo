"""extract.py: the pack's map extract, cut from the basemap (ADR 0036, 0037).

The extract holds every tile that touches the box around the envelope, from
zoom 0 up to the highest zoom whose tiles, counted over all the zooms, keep
within the count policy gives. Policy also gives the highest zoom to try. A
large plan gets a less detailed map; a pack is never refused for its size.

The basemap is OpenStreetMap data (ODbL); its attribution travels in the
extract's metadata, with the stamp.
"""

import math
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pmtiles.reader import MmapSource, Reader
from pmtiles.tile import zxy_to_tileid
from pmtiles.writer import write

from agents.pack.stamp import OSM, Stamp

type Box = tuple[float, float, float, float]

# Web Mercator stops short of the poles.
LIMIT_LATITUDE = 85.0511


@dataclass(frozen=True, slots=True)
class Cut:
    zoom: int
    tiles: int


def _tile(lon: float, lat: float, zoom: int) -> tuple[int, int]:
    lat = max(-LIMIT_LATITUDE, min(LIMIT_LATITUDE, lat))
    n = 2**zoom
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return min(max(x, 0), n - 1), min(max(y, 0), n - 1)


def span(box: Box, zoom: int) -> tuple[int, int, int, int]:
    """The tiles at a zoom that touch a box: x from, x to, y from, y to."""
    west, south, east, north = box
    x0, y0 = _tile(west, north, zoom)
    x1, y1 = _tile(east, south, zoom)
    return x0, x1, y0, y1


def count(box: Box, zoom: int) -> int:
    x0, x1, y0, y1 = span(box, zoom)
    return (x1 - x0 + 1) * (y1 - y0 + 1)


def deepest(box: Box, max_zoom: int, max_tiles: int) -> Cut:
    """The highest zoom, up to max_zoom, whose tiles over all zooms from 0
    keep within max_tiles. Zoom 0 is one tile, so there is always one."""
    total, chosen = 0, Cut(zoom=0, tiles=1)
    for zoom in range(max_zoom + 1):
        total += count(box, zoom)
        if total > max_tiles:
            break
        chosen = Cut(zoom=zoom, tiles=total)
    return chosen


def _wanted(box: Box, zoom: int) -> Iterator[tuple[int, int, int, int]]:
    """(tile id, z, x, y) for every tile to copy, in tile id order."""
    found = []
    for z in range(zoom + 1):
        x0, x1, y0, y1 = span(box, z)
        found += [(zxy_to_tileid(z, x, y), z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    yield from sorted(found)


def cut(basemap: Path, box: Box, max_zoom: int, max_tiles: int, stamp: Stamp, into: Path) -> Cut | None:
    """Write the extract to `into`. Returns the highest zoom it holds and the
    tiles copied, or None when the basemap holds no tile of the box."""
    with basemap.open("rb") as source:
        reader = Reader(MmapSource(source))
        header: dict[str, Any] = dict(reader.header())
        metadata: Mapping[str, Any] = reader.metadata()
        chosen = deepest(box, min(max_zoom, int(header["max_zoom"])), max_tiles)
        copied, reached = 0, 0
        with write(into) as writer:
            for tile_id, z, x, y in _wanted(box, chosen.zoom):
                data = reader.get(z, x, y)
                if data:
                    writer.write_tile(tile_id, data)
                    copied, reached = copied + 1, z
            west, south, east, north = box
            header.update(
                min_lon_e7=int(west * 1e7),
                min_lat_e7=int(south * 1e7),
                max_lon_e7=int(east * 1e7),
                max_lat_e7=int(north * 1e7),
                center_zoom=max(0, reached - 2),
                center_lon_e7=int((west + east) / 2 * 1e7),
                center_lat_e7=int((south + north) / 2 * 1e7),
            )
            given = dict(metadata)
            given["attribution"] = str(metadata.get("attribution") or OSM)
            given["description"] = stamp.text()
            given["gonogo"] = stamp.fields()
            writer.finalize(header, given)
    return Cut(zoom=reached, tiles=copied) if copied else None
