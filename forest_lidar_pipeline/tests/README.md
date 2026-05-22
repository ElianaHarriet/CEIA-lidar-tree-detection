# Testing Guide

## Structure

```
tests/
├── __init__.py
├── conftest.py                    # Shared fixtures for all tests
├── test_ingestion/                # Tests for ingestion stage
│   ├── __init__.py
│   └── test_tiling.py
├── test_segmentation/             # Tests for segmentation stages
│   ├── __init__.py
│   ├── test_clean_border_tiles.py       # Step 15 — border treeID cleanup
│   ├── test_consolidate_global_ids.py   # Step 13 — global ID uniqueness
│   ├── test_generate_tree_outputs.py    # Step 14 — per-tree vector outputs
│   ├── test_report_utils.py             # Stats/classification helpers
│   ├── test_segment_trees.py            # Step 11 — segmentation algorithm
│   ├── test_tree_data_collector.py      # LAZ aggregation helpers
│   └── test_validate_segmentation.py    # Step 12 — validation against Copa.shp
├── test_features/                 # (Future) Feature engineering tests
└── test_models/                   # (Future) Model training tests
```

## Running Tests

### Install test dependencies
```bash
cd forest_lidar_pipeline
uv sync --dev
```

### Run all tests
```bash
uv run pytest
```

### Run all tests including property-based tests
```bash
uv run pytest --hypothesis-show-statistics
```

### Run specific test file
```bash
uv run pytest tests/test_ingestion/test_tiling.py
```

### Run property-based tests only
```bash
uv run pytest tests/test_ingestion/test_tiling_properties.py -v
```

### Run specific test class
```bash
uv run pytest tests/test_ingestion/test_tiling.py::TestGetTileIndices
```

### Run specific test
```bash
uv run pytest tests/test_ingestion/test_tiling.py::TestGetTileIndices::test_single_tile_center_point
```

### Run with coverage report
```bash
uv run pytest --cov=steps --cov-report=html
# Open htmlcov/index.html in browser to see detailed coverage
```

### Skip slow tests
```bash
uv run pytest -m "not slow"
```

### Run only unit tests
```bash
uv run pytest -m unit
```

### Verbose output
```bash
uv run pytest -vv
```

### Stop on first failure
```bash
uv run pytest -x
```

## Test Categories

### Unit Tests (`TestGetTileIndices`)
- Fast, isolated tests of pure functions
- No file I/O, no external dependencies
- Test individual functions like `get_tile_indices()`

### Integration Tests (`TestCreateSpatialTiles`)
- Test full workflows with real file I/O
- Use fixtures to create temporary test data
- Test `create_spatial_tiles()` end-to-end

### Property-Based Tests (`test_tiling_properties.py`)
- **NEW**: Uses Hypothesis to generate hundreds of test cases automatically
- Tests mathematical properties that should always hold
- Examples:
  - "Tile indices must always be non-negative"
  - "Zero overlap means one tile per point"
  - "Increasing overlap never decreases assignments"
- Excellent for finding edge cases in geometric calculations
- Run with `--hypothesis-show-statistics` to see generated examples

### Performance Tests (`TestTilingPerformance`)
- Marked with `@pytest.mark.slow`
- Test memory usage, large files
- Can be skipped for quick test runs

### Edge Cases (`TestTilingEdgeCases`)
- Test boundary conditions
- Error handling
- Unusual inputs (zero overlap, huge overlap, etc.)

## Fixtures (conftest.py)

### `temp_dir`
Provides a temporary directory that's automatically cleaned up after each test.

### `sample_las_file`
Creates a minimal LAS file (200x200m, 10k points) for basic testing.

### `dense_las_file`
Creates a dense LAS file (100x100m, 100k points) simulating INTA data.

### `edge_case_las_file`
Creates LAS with points exactly on tile boundaries for edge case testing.

### `mock_bounds`
Standard bounds dictionary for unit testing.

## Writing New Tests

### Test Naming Convention
- File: `test_<module>.py`
- Class: `Test<Feature>`
- Method: `test_<specific_behavior>`

### Example Test Structure
```python
def test_descriptive_name(fixture1, fixture2):
    """Clear docstring explaining what this tests."""
    # Arrange: Set up test data
    input_data = ...
    
    # Act: Call the function/method being tested
    result = function_under_test(input_data)
    
    # Assert: Verify expected behavior
    assert result == expected_value
```

### Using Fixtures
```python
def test_with_temp_files(temp_dir, sample_las_file):
    # temp_dir is a Path object to temporary directory
    # sample_las_file is a Path to generated test LAS file
    output_dir = temp_dir / "output"
    result = process_file(sample_las_file, output_dir)
    assert result > 0
```

## Coverage Goals

- **Target**: 80%+ coverage for core logic
- **Priority**: 
  1. Core algorithms (tiling, feature extraction)
  2. Data processing pipelines
  3. Model inference
- **Lower priority**: 
  - Visualization code
  - One-off scripts

## CI/CD Integration

Add to `.github/workflows/tests.yml`:
```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      - name: Install uv
        run: pip install uv, use `@pytest.mark.slow` for longer tests
3. **Clarity**: Use descriptive names and docstrings
4. **Coverage**: Aim for 80%+ on critical paths
5. **Fixtures**: Reuse test data via conftest.py
6. **Cleanup**: Use temp directories, clean up after tests
7. **Markers**: Tag slow/integration tests appropriately
8. **Property-based**: Use Hypothesis for geometric/mathematical functions to find edge cases

## Hypothesis (Property-Based Testing)

Hypothesis automatically generates test cases to find edge cases you might miss:

### Example Properties to Test
- **Geometric invariants**: "Points always assigned to valid tiles"
- **Mathematical properties**: "Overlap never decreases assignments"
- **Boundary conditions**: "Center of tile always in that tile"

### Writing Property Tests
```python
from hypothesis import given, strategies as st

@given(
    x=st.floats(min_value=0, max_value=1000),
    y=st.floats(min_value=0, max_value=1000),
    tile_size=st.integers(min_value=10, max_value=200)
)
def test_property_always_holds(x, y, tile_size):
    result = function_under_test(x, y, tile_size)
    assert some_property(result)  # Property that should ALWAYS be true
```

Hypothesis will run this test ~100-200 times with different random inputs and save failing examples.

## Best Practices

1. **Isolation**: Tests should not depend on each other
2. **Speed**: Keep unit tests fast (<1s each)
3. **Clarity**: Use descriptive names and docstrings
4. **Coverage**: Aim for 80%+ on critical paths
5. **Fixtures**: Reuse test data via conftest.py
6. **Cleanup**: Use temp directories, clean up after tests
7. **Markers**: Tag slow/integration tests appropriately

## Troubleshooting

### Import errors
If you get `ModuleNotFoundError`, ensure:
1. You're running from `forest_lidar_pipeline/` directory
2. `PYTHONPATH` includes project root
3. Using `uv run pytest` (not bare `pytest`)

### Fixture not found
Ensure fixture is defined in:
- `conftest.py` (for shared fixtures)
- Same test file (for file-specific fixtures)

### Tests too slow
- Skip slow tests: `pytest -m "not slow"`
- Reduce test data sizes in fixtures
- Use mocks for external dependencies

### Coverage not working
```bash
# Ensure pytest-cov is installed
uv add --dev pytest-cov

# Run with explicit coverage
uv run pytest --cov=steps --cov-report=term
```
