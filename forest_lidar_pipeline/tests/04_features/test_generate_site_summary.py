import pytest
from pathlib import Path
import sys
import json
import pandas as pd
import laspy
import numpy as np
import geopandas as gpd
from shapely.geometry import Point, Polygon
import importlib.util

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import from numbered directory
spec = importlib.util.spec_from_file_location(
    "generate_site_summary",
    Path(__file__).parent.parent.parent / "steps" / "06_site_summary" / "generate_site_summary.py"
)
generate_site_summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generate_site_summary)


def test_generate_site_summary_basic(tmp_path):
    """Test basic site summary generation with mock data."""
    # Setup mock tiles directory
    tiles_dir = tmp_path / "tiles"
    tiles_dir.mkdir()
    
    # Create mock tile with 100x100m bbox
    las = laspy.create(point_format=3, file_version="1.2")
    las.x = np.array([0, 100, 100, 0])
    las.y = np.array([0, 0, 100, 100])
    las.z = np.array([10, 15, 12, 8])
    (tiles_dir / "tile_001.laz").write_text("")  # Create file first
    las.write(tiles_dir / "tile_001.laz")
    
    # Create mock trees.gpkg with 2 trees
    apices = gpd.GeoDataFrame({
        "treeID": [1, 2],
        "height_m": [15.0, 12.0],
        "n_points": [100, 150],
        "geometry": [Point(10, 10), Point(50, 50)]
    }, crs="EPSG:5346")
    
    crowns = gpd.GeoDataFrame({
        "treeID": [1, 2],
        "area_m2": [100.0, 150.0],
        "n_points": [100, 150],
        "height_m": [15.0, 12.0],
        "geometry": [
            Polygon([(5, 5), (15, 5), (15, 15), (5, 15)]),
            Polygon([(45, 45), (55, 45), (55, 55), (45, 55)])
        ]
    }, crs="EPSG:5346")
    
    gpkg_path = tmp_path / "trees.gpkg"
    apices.to_file(gpkg_path, layer="apices", driver="GPKG")
    crowns.to_file(gpkg_path, layer="crowns", driver="GPKG", mode="a")
    
    # Create mock tree_outputs_report
    report = {
        "n_trees": 2,
        "height_stats": {"mean": 13.5, "median": 13.5}
    }
    report_path = tmp_path / "tree_outputs_report.json"
    report_path.write_text(json.dumps(report))
    
    # Output paths
    csv_out = tmp_path / "site_summary.csv"
    json_out = tmp_path / "site_summary_report.json"
    
    generate_site_summary.main(
        tiles_dir=tiles_dir,
        gpkg_path=gpkg_path,
        tree_outputs_report_path=report_path,
        output_csv=csv_out,
        output_json=json_out,
        site_name="test_site"
    )
    
    # Verify CSV exists and has correct data
    assert csv_out.exists()
    df = pd.read_csv(csv_out)
    assert len(df) == 2  # 1 tile + 1 TOTAL
    
    # Check TOTAL row
    total_row = df[df["tile"] == "TOTAL"].iloc[0]
    assert total_row["site"] == "test_site"
    assert total_row["n_individuos"] == 2
    assert total_row["area_ha"] == pytest.approx(1.0, rel=0.01)  # 100x100m = 1 ha
    assert total_row["densidad_ind_ha"] == pytest.approx(2.0, rel=0.01)  # 2 trees / 1 ha
    
    # Verify JSON exists and has correct structure
    assert json_out.exists()
    with open(json_out) as f:
        result = json.load(f)
    
    assert result["status"] == "OK"
    assert result["trees"]["n_individuos"] == 2
    assert result["trees"]["densidad_ind_ha"] == pytest.approx(2.0, rel=0.01)
    assert result["site"]["area_ha"] == pytest.approx(1.0, rel=0.01)
    assert result["site"]["name"] == "test_site"
    assert "coverage" in result
    assert "crown_area_total_m2" in result["coverage"]


def test_consistency_check_detects_mismatch(tmp_path):
    """Test that consistency checks detect mismatches between reports."""
    # Setup mock tiles directory
    tiles_dir = tmp_path / "tiles"
    tiles_dir.mkdir()
    
    # Create mock tile
    las = laspy.create(point_format=3, file_version="1.2")
    las.x = np.array([0, 100])
    las.y = np.array([0, 100])
    las.z = np.array([10, 10])
    (tiles_dir / "tile_001.laz").write_text("")
    las.write(tiles_dir / "tile_001.laz")
    
    # Create mock trees.gpkg with 2 trees
    apices = gpd.GeoDataFrame({
        "treeID": [1, 2],
        "height_m": [15.0, 12.0],
        "n_points": [100, 150],
        "geometry": [Point(10, 10), Point(50, 50)]
    }, crs="EPSG:5346")
    
    crowns = gpd.GeoDataFrame({
        "treeID": [1, 2],
        "area_m2": [100.0, 150.0],
        "n_points": [100, 150],
        "height_m": [15.0, 12.0],
        "geometry": [
            Polygon([(5, 5), (15, 5), (15, 15), (5, 15)]),
            Polygon([(45, 45), (55, 45), (55, 55), (45, 55)])
        ]
    }, crs="EPSG:5346")
    
    gpkg_path = tmp_path / "trees.gpkg"
    apices.to_file(gpkg_path, layer="apices", driver="GPKG")
    crowns.to_file(gpkg_path, layer="crowns", driver="GPKG", mode="a")
    
    # Create mock tree_outputs_report with DIFFERENT count (3 instead of 2)
    report = {
        "n_trees": 3,  # Mismatch!
        "height_stats": {"mean": 13.5}
    }
    report_path = tmp_path / "tree_outputs_report.json"
    report_path.write_text(json.dumps(report))
    
    # Output paths
    csv_out = tmp_path / "site_summary.csv"
    json_out = tmp_path / "site_summary_report.json"
    
    generate_site_summary.main(
        tiles_dir=tiles_dir,
        gpkg_path=gpkg_path,
        tree_outputs_report_path=report_path,
        output_csv=csv_out,
        output_json=json_out,
        site_name="test_site"
    )
    
    # Verify JSON report has WARNING status due to mismatch
    with open(json_out) as f:
        result = json.load(f)
    
    assert result["status"] == "WARNING"
    assert "quality_checks" in result
    assert "consistency_hu3_vs_hu4" in result["quality_checks"]
    
    consistency = result["quality_checks"]["consistency_hu3_vs_hu4"]
    assert consistency["n_trees_tree_outputs_report"] == 3
    assert consistency["n_trees_apices_layer"] == 2
    assert consistency["n_trees_crowns_layer"] == 2
    assert consistency["match"] is False
    assert consistency["diff_pct"] > 0


def test_generate_geojson_with_tile_metrics(tmp_path):
    """Test that GeoJSON with tile metrics is generated correctly."""
    tiles_dir = tmp_path / "tiles"
    tiles_dir.mkdir()

    las1 = laspy.create(point_format=3, file_version="1.2")
    las1.x = np.array([0, 100, 100, 0])
    las1.y = np.array([0, 0, 100, 100])
    las1.z = np.array([10, 15, 12, 8])
    las1.write(tiles_dir / "tile_001.laz")

    las2 = laspy.create(point_format=3, file_version="1.2")
    las2.x = np.array([100, 200, 200, 100])
    las2.y = np.array([0, 0, 100, 100])
    las2.z = np.array([8, 12, 10, 14])
    las2.write(tiles_dir / "tile_002.laz")

    apices = gpd.GeoDataFrame(
        {
            "treeID": [1, 2, 3, 4],
            "height_m": [15.0, 12.0, 10.0, 14.0],
            "n_points": [100, 150, 80, 120],
            "geometry": [Point(50, 50), Point(70, 70), Point(150, 50), Point(170, 70)],
        },
        crs="EPSG:5346",
    )

    crowns = gpd.GeoDataFrame(
        {
            "treeID": [1, 2, 3, 4],
            "area_m2": [100.0, 150.0, 90.0, 110.0],
            "n_points": [100, 150, 80, 120],
            "height_m": [15.0, 12.0, 10.0, 14.0],
            "geometry": [
                Polygon([(45, 45), (55, 45), (55, 55), (45, 55)]),
                Polygon([(65, 65), (75, 65), (75, 75), (65, 75)]),
                Polygon([(145, 45), (155, 45), (155, 55), (145, 55)]),
                Polygon([(165, 65), (175, 65), (175, 75), (165, 75)]),
            ],
        },
        crs="EPSG:5346",
    )

    gpkg_path = tmp_path / "trees.gpkg"
    apices.to_file(gpkg_path, layer="apices", driver="GPKG")
    crowns.to_file(gpkg_path, layer="crowns", driver="GPKG", mode="a")

    report_path = tmp_path / "tree_outputs_report.json"
    report_path.write_text(json.dumps({"n_trees": 4, "height_stats": {"mean": 12.75}}))

    csv_out = tmp_path / "site_summary.csv"
    json_out = tmp_path / "site_summary_report.json"
    geojson_out = tmp_path / "site_summary_tiles.geojson"

    generate_site_summary.main(
        tiles_dir=tiles_dir,
        gpkg_path=gpkg_path,
        tree_outputs_report_path=report_path,
        output_csv=csv_out,
        output_json=json_out,
        output_geojson=geojson_out,
        site_name="test_site",
    )

    assert geojson_out.exists()
    gdf = gpd.read_file(geojson_out)

    assert len(gdf) == 2

    expected_cols = [
        "site",
        "tile",
        "area_ha",
        "n_individuos",
        "densidad_ind_ha",
        "crown_area_gross_ha",
        "crown_area_net_ha",
        "coverage_pct_net",
        "geometry",
    ]
    for col in expected_cols:
        assert col in gdf.columns

    assert all(gdf.geometry.type == "Polygon")
    assert gdf.crs == "EPSG:5346"
    assert gdf["n_individuos"].sum() == 4
    assert all(gdf["densidad_ind_ha"] > 0)


def test_detect_site_name_from_segmented_tile_name(tmp_path):
    """Site name detection should strip the segmented tile suffixes."""
    tiles_dir = tmp_path / "segmented_tiles"
    tiles_dir.mkdir()
    (tiles_dir / "IA_LIDAR_Data_001_tile_000_001.laz").write_text("")

    assert generate_site_summary._detect_site_name(tiles_dir, tmp_path / "trees.gpkg") == "IA_LIDAR_Data_001"
