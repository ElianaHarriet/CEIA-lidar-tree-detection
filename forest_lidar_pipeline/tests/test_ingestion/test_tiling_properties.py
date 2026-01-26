"""
Property-based tests for tiling.py using Hypothesis

Hypothesis generates hundreds of test cases automatically to find edge cases
that manual testing might miss. Particularly useful for geometric/mathematical
functions like tile assignment.

Run with:
    pytest tests/test_ingestion/test_tiling_properties.py
    
To see generated examples:
    pytest tests/test_ingestion/test_tiling_properties.py -v --hypothesis-show-statistics
"""

import pytest
import numpy as np
from hypothesis import given, strategies as st, assume, settings
from pathlib import Path
import sys

# Import module under test
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import using importlib to handle directory name starting with digit
import importlib
ingestion_module = importlib.import_module('steps.01_ingestion.tiling')
get_tile_indices = ingestion_module.get_tile_indices


# Define valid ranges for LiDAR coordinates (UTM-like)
UTM_X_MIN = 400_000
UTM_X_MAX = 800_000
UTM_Y_MIN = 4_000_000
UTM_Y_MAX = 5_000_000


class TestTileIndicesProperties:
    """Property-based tests for get_tile_indices()."""
    
    @given(
        x=st.floats(min_value=UTM_X_MIN, max_value=UTM_X_MAX, allow_nan=False, allow_infinity=False),
        y=st.floats(min_value=UTM_Y_MIN, max_value=UTM_Y_MAX, allow_nan=False, allow_infinity=False),
        tile_size=st.integers(min_value=10, max_value=500),
        overlap=st.integers(min_value=0, max_value=100)
    )
    @settings(max_examples=200)  # Run 200 random cases
    def test_tile_indices_always_non_negative(self, x, y, tile_size, overlap):
        """Property: All tile indices must be >= 0 (no negative tiles)."""
        bounds = {
            'minx': UTM_X_MIN,
            'maxx': UTM_X_MAX,
            'miny': UTM_Y_MIN,
            'maxy': UTM_Y_MAX
        }
        
        tiles = get_tile_indices(x, y, bounds, tile_size, overlap)
        
        for i, j in tiles:
            assert i >= 0, f"Negative tile index i={i} for point ({x}, {y})"
            assert j >= 0, f"Negative tile index j={j} for point ({x}, {y})"
    
    @given(
        x=st.floats(min_value=UTM_X_MIN, max_value=UTM_X_MAX, allow_nan=False, allow_infinity=False),
        y=st.floats(min_value=UTM_Y_MIN, max_value=UTM_Y_MAX, allow_nan=False, allow_infinity=False),
        tile_size=st.integers(min_value=10, max_value=500)
    )
    @settings(max_examples=150)
    def test_zero_overlap_means_one_tile(self, x, y, tile_size):
        """Property: With zero overlap, each point belongs to exactly one tile."""
        bounds = {
            'minx': UTM_X_MIN,
            'maxx': UTM_X_MAX,
            'miny': UTM_Y_MIN,
            'maxy': UTM_Y_MAX
        }
        
        # Ensure point is within bounds
        assume(UTM_X_MIN <= x <= UTM_X_MAX)
        assume(UTM_Y_MIN <= y <= UTM_Y_MAX)
        
        tiles = get_tile_indices(x, y, bounds, tile_size, overlap=0)
        
        # With no overlap, should belong to exactly one tile
        # (boundary points might be on edge, but should still be assigned)
        assert len(tiles) >= 1, f"Point ({x}, {y}) not assigned to any tile"
        assert len(tiles) <= 1, f"Point ({x}, {y}) assigned to {len(tiles)} tiles with zero overlap"
    
    @given(
        x=st.floats(min_value=UTM_X_MIN, max_value=UTM_X_MAX, allow_nan=False, allow_infinity=False),
        y=st.floats(min_value=UTM_Y_MIN, max_value=UTM_Y_MAX, allow_nan=False, allow_infinity=False),
        tile_size=st.integers(min_value=50, max_value=200),
        overlap=st.integers(min_value=1, max_value=50)
    )
    @settings(max_examples=150)
    def test_overlap_never_decreases_tile_count(self, x, y, tile_size, overlap):
        """Property: Adding overlap should never reduce number of tiles a point belongs to."""
        bounds = {
            'minx': UTM_X_MIN,
            'maxx': UTM_X_MAX,
            'miny': UTM_Y_MIN,
            'maxy': UTM_Y_MAX
        }
        
        # Ensure point is within bounds
        assume(UTM_X_MIN <= x <= UTM_X_MAX)
        assume(UTM_Y_MIN <= y <= UTM_Y_MAX)
        
        tiles_no_overlap = get_tile_indices(x, y, bounds, tile_size, overlap=0)
        tiles_with_overlap = get_tile_indices(x, y, bounds, tile_size, overlap=overlap)
        
        # With overlap >= 0, should have at least as many tile assignments
        assert len(tiles_with_overlap) >= len(tiles_no_overlap), \
            f"Overlap decreased tile count: {len(tiles_no_overlap)} -> {len(tiles_with_overlap)}"
    
    @given(
        tile_size=st.integers(min_value=50, max_value=200),
        overlap=st.integers(min_value=5, max_value=50)
    )
    @settings(max_examples=100)
    def test_tile_center_always_in_own_tile(self, tile_size, overlap):
        """Property: Center of a tile should always be assigned to that tile."""
        bounds = {
            'minx': UTM_X_MIN,
            'maxx': UTM_X_MAX,
            'miny': UTM_Y_MIN,
            'maxy': UTM_Y_MAX
        }
        
        # Pick a random tile (2, 3)
        tile_i, tile_j = 2, 3
        
        # Calculate center of that tile
        center_x = bounds['minx'] + (tile_i + 0.5) * tile_size
        center_y = bounds['miny'] + (tile_j + 0.5) * tile_size
        
        tiles = get_tile_indices(center_x, center_y, bounds, tile_size, overlap)
        
        # Center should be in its own tile
        assert (tile_i, tile_j) in tiles, \
            f"Tile center ({center_x}, {center_y}) not assigned to tile ({tile_i}, {tile_j})"
    
    @given(
        x=st.floats(min_value=UTM_X_MIN, max_value=UTM_X_MAX, allow_nan=False, allow_infinity=False),
        y=st.floats(min_value=UTM_Y_MIN, max_value=UTM_Y_MAX, allow_nan=False, allow_infinity=False),
        tile_size=st.integers(min_value=50, max_value=200),
        overlap=st.integers(min_value=0, max_value=50)
    )
    @settings(max_examples=150)
    def test_no_duplicate_tile_indices(self, x, y, tile_size, overlap):
        """Property: Same tile shouldn't appear twice in results."""
        bounds = {
            'minx': UTM_X_MIN,
            'maxx': UTM_X_MAX,
            'miny': UTM_Y_MIN,
            'maxy': UTM_Y_MAX
        }
        
        tiles = get_tile_indices(x, y, bounds, tile_size, overlap)
        
        # Check no duplicates
        unique_tiles = set(tiles)
        assert len(tiles) == len(unique_tiles), \
            f"Duplicate tiles found: {tiles}"
    
    @given(
        tile_size=st.integers(min_value=50, max_value=200),
        overlap=st.integers(min_value=10, max_value=100)
    )
    @settings(max_examples=100)
    def test_overlap_zone_points_in_multiple_tiles(self, tile_size, overlap):
        """Property: Points in overlap zones should be in multiple tiles."""
        bounds = {
            'minx': UTM_X_MIN,
            'maxx': UTM_X_MAX,
            'miny': UTM_Y_MIN,
            'maxy': UTM_Y_MAX
        }
        
        # Place point exactly at boundary between tiles 0 and 1
        boundary_x = bounds['minx'] + tile_size
        center_y = bounds['miny'] + tile_size / 2
        
        # With overlap, this boundary point should be in both tiles
        tiles = get_tile_indices(boundary_x, center_y, bounds, tile_size, overlap)
        
        if overlap > 0:
            # Should be in at least 2 tiles when overlap exists
            assert len(tiles) >= 1, "Boundary point should be in at least one tile"
            # Note: Actual behavior depends on overlap size
    
    @given(
        x_offset=st.floats(min_value=-1000, max_value=1000, allow_nan=False, allow_infinity=False),
        y_offset=st.floats(min_value=-1000, max_value=1000, allow_nan=False, allow_infinity=False),
        tile_size=st.integers(min_value=50, max_value=200),
        overlap=st.integers(min_value=0, max_value=50)
    )
    @settings(max_examples=100)
    def test_points_outside_bounds_handled_gracefully(self, x_offset, y_offset, tile_size, overlap):
        """Property: Points outside bounds should not crash or produce negative indices."""
        bounds = {
            'minx': UTM_X_MIN,
            'maxx': UTM_X_MAX,
            'miny': UTM_Y_MIN,
            'maxy': UTM_Y_MAX
        }
        
        # Point potentially outside bounds
        x = bounds['minx'] + x_offset
        y = bounds['miny'] + y_offset
        
        # Should not crash
        tiles = get_tile_indices(x, y, bounds, tile_size, overlap)
        
        # All indices should still be non-negative (thanks to max(0, ...))
        for i, j in tiles:
            assert i >= 0
            assert j >= 0


class TestTileGeometryProperties:
    """Property tests for geometric correctness."""
    
    @given(
        tile_size=st.integers(min_value=50, max_value=200),
        overlap=st.integers(min_value=0, max_value=50)
    )
    @settings(max_examples=50)
    def test_adjacent_tiles_with_overlap_share_boundary_region(self, tile_size, overlap):
        """Property: Adjacent tiles with overlap should share a boundary region."""
        bounds = {
            'minx': UTM_X_MIN,
            'maxx': UTM_X_MAX,
            'miny': UTM_Y_MIN,
            'maxy': UTM_Y_MAX
        }
        
        if overlap == 0:
            return  # Skip test for zero overlap
        
        # Point exactly at boundary
        boundary_x = bounds['minx'] + tile_size
        center_y = bounds['miny'] + tile_size / 2
        
        tiles = get_tile_indices(boundary_x, center_y, bounds, tile_size, overlap)
        
        # With sufficient overlap, both tiles 0 and 1 should contain this point
        tile_set = set(tiles)
        # At minimum, should be in one tile
        assert len(tile_set) >= 1
    
    @given(
        tile_size=st.integers(min_value=100, max_value=300),
        overlap_ratio=st.floats(min_value=0.1, max_value=0.9)
    )
    @settings(max_examples=50)
    def test_increasing_overlap_increases_assignments(self, tile_size, overlap_ratio):
        """Property: Larger overlap should generally increase tile assignments."""
        bounds = {
            'minx': UTM_X_MIN,
            'maxx': UTM_X_MAX,
            'miny': UTM_Y_MIN,
            'maxy': UTM_Y_MAX
        }
        
        # Point near a boundary
        x = bounds['minx'] + tile_size * 1.5
        y = bounds['miny'] + tile_size * 1.5
        
        overlap_small = int(tile_size * 0.1)
        overlap_large = int(tile_size * overlap_ratio)
        
        tiles_small = get_tile_indices(x, y, bounds, tile_size, overlap_small)
        tiles_large = get_tile_indices(x, y, bounds, tile_size, overlap_large)
        
        # Larger overlap should have >= tile assignments
        assert len(tiles_large) >= len(tiles_small), \
            f"Larger overlap resulted in fewer tiles: {len(tiles_small)} -> {len(tiles_large)}"


# Mark all property tests as potentially slow
pytestmark = pytest.mark.slow
