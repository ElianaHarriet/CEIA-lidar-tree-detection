### DRAFT ###
import pdal
import json
import numpy as np
from pathlib import Path

def get_bounds(input_path):
    """Get the XYZ bounds of the point cloud."""
    pipeline_dict = [
        str(input_path),
        {
            "type": "filters.info"
        }
    ]
    pipeline = pdal.Pipeline(json.dumps(pipeline_dict))
    pipeline.execute()
    
    metadata = json.loads(pipeline.metadata)
    stats = metadata['metadata']['filters.info'][0]['bbox']
    
    return {
        'minx': stats['minx'],
        'maxx': stats['maxx'],
        'miny': stats['miny'],
        'maxy': stats['maxy']
    }

def create_spatial_tiles(input_path, output_dir, tile_size=100, overlap=15):
    """
    Split point cloud into spatial tiles with overlap to avoid cutting trees.
    
    Args:
        input_path: Path to input .laz file
        output_dir: Directory for output tiles
        tile_size: Size of each tile in meters (e.g., 100m x 100m)
        overlap: Overlap buffer in meters (e.g., 15m on each side)
                 This ensures trees near boundaries are fully captured
    
    Example:
        tile_size=100, overlap=15 means:
        - Tile 0,0: X[0-100], Y[0-100] + 15m buffer on all sides
        - Tile 1,0: X[100-200], Y[0-100] + 15m buffer
        - Overlap zone: X[85-115] is covered by both tiles
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Get extent of the entire point cloud
    bounds = get_bounds(input_path)
    
    print(f"Processing: {input_path.name}")
    print(f"Bounds: X[{bounds['minx']:.1f}, {bounds['maxx']:.1f}], "
          f"Y[{bounds['miny']:.1f}, {bounds['maxy']:.1f}]")
    
    # Calculate number of tiles needed
    x_range = bounds['maxx'] - bounds['minx']
    y_range = bounds['maxy'] - bounds['miny']
    
    n_tiles_x = int(np.ceil(x_range / tile_size))
    n_tiles_y = int(np.ceil(y_range / tile_size))
    
    print(f"Creating {n_tiles_x} x {n_tiles_y} = {n_tiles_x * n_tiles_y} tiles")
    print(f"Tile size: {tile_size}m x {tile_size}m with {overlap}m overlap")
    
    tile_count = 0
    
    # Generate tiles with overlap
    for i in range(n_tiles_x):
        for j in range(n_tiles_y):
            # Calculate tile boundaries WITH overlap buffer
            xmin = bounds['minx'] + (i * tile_size) - overlap
            xmax = bounds['minx'] + ((i + 1) * tile_size) + overlap
            ymin = bounds['miny'] + (j * tile_size) - overlap
            ymax = bounds['miny'] + ((j + 1) * tile_size) + overlap
            
            # Crop to file using PDAL filters.crop
            output_file = output_dir / f"{input_path.stem}_tile_{i:03d}_{j:03d}.laz"
            
            pipeline_dict = [
                str(input_path),
                {
                    "type": "filters.crop",
                    "bounds": f"([{xmin}, {xmax}], [{ymin}, {ymax}])"
                },
                {
                    "type": "writers.las",
                    "filename": str(output_file),
                    "compression": "true",
                    "minor_version": 4  # LAZ 1.4 format
                }
            ]
            
            pipeline = pdal.Pipeline(json.dumps(pipeline_dict))
            count = pipeline.execute()
            
            # Only keep tiles with actual points
            if count > 0:
                tile_count += 1
                print(f"  Tile [{i},{j}]: {count:,} points -> {output_file.name}")
            else:
                # Remove empty tile files
                if output_file.exists():
                    output_file.unlink()
    
    print(f"Created {tile_count} non-empty tiles\n")
    return tile_count

if __name__ == "__main__":
    # Process all raw LAZ files
    raw_dir = Path("data/01_raw")
    output_dir = Path("data/01_raw_tiles")
    
    raw_files = list(raw_dir.glob("*.laz")) + list(raw_dir.glob("*.las"))
    
    if not raw_files:
        print(f"No .laz or .las files found in {raw_dir}")
        exit(1)
    
    print(f"Found {len(raw_files)} file(s) to process\n")
    
    total_tiles = 0
    for input_file in raw_files:
        tiles = create_spatial_tiles(
            input_file, 
            output_dir,
            tile_size=100,    # 100m x 100m tiles (adjust based on tree density)
            overlap=15        # 15m overlap (typical tree crown radius is 5-10m)
        )
        total_tiles += tiles
    
    print(f"DONE: {total_tiles} total tiles created in {output_dir}")