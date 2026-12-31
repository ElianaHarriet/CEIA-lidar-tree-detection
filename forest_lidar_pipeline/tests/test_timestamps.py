"""
Tests for steps/timestamps.py — fixed LAZ headers and GPKG last_change
for deterministic DVC outputs.
"""

import sqlite3
import sys
from datetime import date
from pathlib import Path

import laspy

sys.path.insert(0, str(Path(__file__).parent.parent))
from steps.timestamps import (
    FIXED_DATE,
    FIXED_GENERATING_SOFTWARE,
    FIXED_LAST_CHANGE,
    pdal_las_header_opts,
    pin_gpkg_last_change,
    pin_las_header,
)


# ---------------------------------------------------------------------------
# PDAL options
# ---------------------------------------------------------------------------

def test_pdal_opts_pin_date_and_software():
    opts = pdal_las_header_opts()
    assert opts["creation_doy"] == 1
    assert opts["creation_year"] == 2000
    assert opts["software_id"] == FIXED_GENERATING_SOFTWARE
    # LAS software_id field is 32 bytes
    assert len(opts["software_id"].encode()) <= 32
    # Keys must be valid writers.las options
    assert set(opts) == {"creation_doy", "creation_year", "software_id"}


# ---------------------------------------------------------------------------
# laspy header pinning
# ---------------------------------------------------------------------------

def test_pin_las_header_sets_fixed_values():
    header = laspy.LasHeader(point_format=3, version="1.4")
    header.creation_date = date.today()
    header.generating_software = "laspy 9.9.9"
    header.system_identifier = "OTRA"

    pin_las_header(header)

    assert header.creation_date == FIXED_DATE
    assert header.generating_software == FIXED_GENERATING_SOFTWARE
    assert header.system_identifier == FIXED_GENERATING_SOFTWARE


def test_pin_las_header_survives_write_read(sample_las_file, temp_dir):
    las = laspy.read(sample_las_file)
    pin_las_header(las.header)

    out = temp_dir / "pinned.laz"
    las.write(out)

    reread = laspy.read(out)
    assert reread.header.creation_date == FIXED_DATE
    assert reread.header.generating_software == FIXED_GENERATING_SOFTWARE
    assert len(reread.points) == len(las.points)


def test_two_pinned_writes_are_byte_identical(sample_las_file, temp_dir):
    """Same input + pinned header => identical bytes (the whole point for DVC)."""
    a, b = temp_dir / "a.laz", temp_dir / "b.laz"

    las = laspy.read(sample_las_file)
    pin_las_header(las.header)
    las.write(a)

    las = laspy.read(sample_las_file)
    pin_las_header(las.header)
    las.write(b)

    assert a.read_bytes() == b.read_bytes()


# ---------------------------------------------------------------------------
# GPKG last_change pinning
# ---------------------------------------------------------------------------

def test_pin_gpkg_last_change(temp_dir):
    import geopandas as gpd
    from shapely.geometry import Point

    path = temp_dir / "t.gpkg"
    gdf = gpd.GeoDataFrame({"id": [1, 2]}, geometry=[Point(0, 0), Point(1, 1)], crs="EPSG:4326")
    gdf.to_file(path, layer="apices", driver="GPKG")
    gdf.to_file(path, layer="crowns", driver="GPKG", mode="a")

    # Simulate GDAL writing the run timestamp
    con = sqlite3.connect(path)
    con.execute("UPDATE gpkg_contents SET last_change = '2026-11-29T10:00:00.000Z'")
    con.commit()
    con.close()

    pin_gpkg_last_change(path)

    con = sqlite3.connect(path)
    rows = con.execute("SELECT last_change FROM gpkg_contents").fetchall()
    con.close()
    assert rows, "gpkg_contents must have entries"
    assert all(r[0] == FIXED_LAST_CHANGE for r in rows)
