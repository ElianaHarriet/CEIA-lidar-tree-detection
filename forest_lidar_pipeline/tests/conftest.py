"""
Pytest configuration and shared fixtures for all tests.

Fixtures defined here are available to all test modules.
"""

import sys

import pytest
import numpy as np
import laspy
from pathlib import Path
import tempfile
import shutil


@pytest.fixture
def temp_dir():
    """
    Create a temporary directory for test outputs.
    Automatically cleaned up after test.
    """
    temp_path = Path(tempfile.mkdtemp())
    yield temp_path
    shutil.rmtree(temp_path, ignore_errors=True)


@pytest.fixture
def sample_las_file(temp_dir):
    """
    Create a minimal LAS file for testing.
    
    Creates a 200x200m area with 10,000 points in a grid pattern.
    UTM-like coordinates starting at (500000, 4500000).
    """
    # Create header (LAZ 1.4, point format 6)
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]
    
    # Generate grid of points (200m x 200m, 100x100 grid = 10,000 points)
    x_coords = np.linspace(500000, 500200, 100)
    y_coords = np.linspace(4500000, 4500200, 100)
    xx, yy = np.meshgrid(x_coords, y_coords)
    
    # Flatten to 1D arrays
    x = xx.flatten()
    y = yy.flatten()
    z = np.random.uniform(10, 30, size=len(x))  # Random heights 10-30m
    
    # Create point record
    las_data = laspy.ScaleAwarePointRecord.zeros(len(x), header=header)
    las_data.x = x
    las_data.y = y
    las_data.z = z
    
    # Add classification (ground=2, vegetation=5)
    las_data.classification = np.random.choice([2, 5], size=len(x))
    
    # Add intensity
    las_data.intensity = np.random.randint(0, 65535, size=len(x))
    
    # Write to file
    output_path = temp_dir / "test_sample.laz"
    with laspy.open(output_path, mode='w', header=header) as writer:
        writer.write_points(las_data)
    
    return output_path


@pytest.fixture
def dense_las_file(temp_dir):
    """
    Create a denser LAS file simulating INTA data characteristics.
    
    Creates a 100x100m area with 100,000 points (10 pts/m²).
    Includes multiple return types and classification codes.
    """
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.001, 0.001, 0.001]  # mm precision
    header.offsets = [600000, 4600000, 0]
    
    # Dense grid: 100m x 100m with ~10 pts/m² = 100,000 points
    n_points = 100_000
    x = np.random.uniform(600000, 600100, n_points)
    y = np.random.uniform(4600000, 4600100, n_points)
    z = np.random.uniform(5, 40, n_points)
    
    # Create point record
    las_data = laspy.ScaleAwarePointRecord.zeros(n_points, header=header)
    las_data.x = x
    las_data.y = y
    las_data.z = z
    
    # Realistic classifications for forest data
    # 2=ground, 3=low_veg, 4=medium_veg, 5=high_veg, 6=building
    las_data.classification = np.random.choice(
        [2, 3, 4, 5, 6], 
        size=n_points, 
        p=[0.1, 0.2, 0.3, 0.35, 0.05]  # Weights
    )
    
    # Intensity values
    las_data.intensity = np.random.randint(100, 50000, n_points)
    
    # Write to file
    output_path = temp_dir / "test_dense.laz"
    with laspy.open(output_path, mode='w', header=header) as writer:
        writer.write_points(las_data)
    
    return output_path


@pytest.fixture
def edge_case_las_file(temp_dir):
    """
    Create LAS file with edge cases for robust testing:
    - Points exactly on tile boundaries
    - Very small extent (tests edge tile calculations)
    - Irregular distribution
    """
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [700000, 4700000, 0]
    
    # Create specific edge case points
    x = np.array([
        700000.0,      # Exactly at minx
        700050.0,      # Middle of first tile
        700100.0,      # Exactly at tile boundary (if tile_size=100)
        700150.0,      # Middle of second tile
        700200.0,      # Exactly at maxx
    ])
    
    y = np.array([
        4700000.0,     # Exactly at miny
        4700050.0,     # Middle
        4700100.0,     # Tile boundary
        4700150.0,     # Middle
        4700200.0,     # Exactly at maxy
    ])
    
    # Expand to grid (5x5 = 25 points)
    xx, yy = np.meshgrid(x, y)
    x_flat = xx.flatten()
    y_flat = yy.flatten()
    z_flat = np.random.uniform(10, 20, len(x_flat))
    
    las_data = laspy.ScaleAwarePointRecord.zeros(len(x_flat), header=header)
    las_data.x = x_flat
    las_data.y = y_flat
    las_data.z = z_flat
    las_data.classification = np.full(len(x_flat), 5)
    
    output_path = temp_dir / "test_edge_case.laz"
    with laspy.open(output_path, mode='w', header=header) as writer:
        writer.write_points(las_data)
    
    return output_path


@pytest.fixture
def mock_bounds():
    """Standard test bounds for unit testing."""
    return {
        'minx': 500000.0,
        'maxx': 500200.0,
        'miny': 4500000.0,
        'maxy': 4500200.0
    }
