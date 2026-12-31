### DRAFT ###
"""
Spatial Tiling with Overlap for LiDAR Point Clouds

OPTIMIZED FOR DENSE POINT CLOUDS (INTA data).
Includes safety mechanisms for re-runs (prevents data duplication).

Uses laspy for streaming read (reads file once) and distributes points
to tiles in memory. 
    
For 80GB dense files:
- Single file read pass
- Memory-efficient chunked processing (5M points/chunk)
- LAZ 1.4 format for optimal compression
- overwrite-safe: Handles existing files correctly
"""

import json
import laspy
import numpy as np
import sys
from pathlib import Path
from collections import defaultdict
import logging

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timestamps import pin_las_header

# Configurar logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

def get_tile_indices(x, y, bounds, tile_size, overlap):
    """
    Determine which tile(s) a point belongs to, considering overlap.
    Returns list of (i, j) tile indices.
    """
    tiles = []
    
    # Calculate which tiles could contain this point
    # Using max/min ensures we don't go out of logical bounds
    i_min = max(0, int(np.floor((x - bounds['minx'] - overlap) / tile_size)))
    i_max = int(np.floor((x - bounds['minx'] + overlap) / tile_size))
    j_min = max(0, int(np.floor((y - bounds['miny'] - overlap) / tile_size)))
    j_max = int(np.floor((y - bounds['miny'] + overlap) / tile_size))
    
    for i in range(i_min, i_max + 1):
        for j in range(j_min, j_max + 1):
            # Tile base bounds (no overlap)
            tile_xmin = bounds['minx'] + (i * tile_size)
            tile_xmax = bounds['minx'] + ((i + 1) * tile_size)
            tile_ymin = bounds['miny'] + (j * tile_size)
            tile_ymax = bounds['miny'] + ((j + 1) * tile_size)
            
            # Extend bounds by overlap for point inclusion
            if (tile_xmin - overlap <= x <= tile_xmax + overlap and 
                tile_ymin - overlap <= y <= tile_ymax + overlap):
                tiles.append((i, j))
    
    return tiles

def create_spatial_tiles(input_path, output_dir, tile_size=100, overlap=15, chunk_size=5_000_000):
    """
    Split point cloud into spatial tiles with overlap.
    Safe against re-runs (overwrites old files on first write).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    
    logging.info(f"Opening: {input_path.name}")
    
    # Track which tiles have been initialized (cleared) in this run
    # This prevents appending to garbage from previous failed runs
    initialized_tiles = set()
    
    with laspy.open(input_path) as las_file:
        header = las_file.header
        bounds = {
            'minx': header.x_min, 'maxx': header.x_max,
            'miny': header.y_min, 'maxy': header.y_max
        }
        total_points = header.point_count
        
        # Calculate grid dimensions just for info
        x_range = bounds['maxx'] - bounds['minx']
        y_range = bounds['maxy'] - bounds['miny']
        n_tiles_x = int(np.ceil(x_range / tile_size))
        n_tiles_y = int(np.ceil(y_range / tile_size))
        
        logging.info(f"Grid: {n_tiles_x} x {n_tiles_y} tiles (Size: {tile_size}m, Overlap: {overlap}m)")
        
        # Initialize tile writers info
        tile_writers = {}
        tile_points = defaultdict(list)
        
        points_processed = 0
        
        for chunk in las_file.chunk_iterator(chunk_size):
            points_processed += len(chunk)
            xs = chunk.x
            ys = chunk.y
            
            # --- CRITICAL PERFORMANCE SECTION ---
            # Loop overhead is high here for 5M points. 
            # Ideally vectorized, but keeping explicit loop for safety/correctness
            for idx in range(len(xs)):
                x, y = xs[idx], ys[idx]
                tile_indices = get_tile_indices(x, y, bounds, tile_size, overlap)
                
                for (i, j) in tile_indices:
                    tile_key = (i, j)
                    
                    if tile_key not in tile_writers:
                        output_file = output_dir / f"{input_path.stem}_tile_{i:03d}_{j:03d}.laz"
                        # Use point format 7 for LAZ 1.4 when source is ≤3 (format 7 has native RGB like format 3)
                        point_format = 7 if header.point_format.id <= 3 else header.point_format.id
                        tile_writers[tile_key] = {
                            'path': output_file,
                            'header': laspy.LasHeader(point_format=point_format, version="1.4")
                        }
                        tile_writers[tile_key]['header'].scales = header.scales
                        tile_writers[tile_key]['header'].offsets = header.offsets
                        pin_las_header(tile_writers[tile_key]['header'])
                    
                    tile_points[tile_key].append(idx)
            # -------------------------------------

            # Write accumulated points
            for tile_key, point_indices in tile_points.items():
                if not point_indices:
                    continue
                    
                output_file = tile_writers[tile_key]['path']
                tile_header = tile_writers[tile_key]['header']
                
                # Extract points
                tile_data = laspy.ScaleAwarePointRecord.zeros(len(point_indices), header=tile_header)
                for attr in chunk.point_format.dimension_names:
                    # Defensive: some dimensions may be partially populated in chunks
                    # This prevents crashes from malformed or incomplete dimension data
                    try:
                        setattr(tile_data, attr, getattr(chunk, attr)[point_indices])
                    except (AttributeError, IndexError, ValueError):
                        # Skip problematic dimensions (rare but possible in noisy data)
                        logging.warning(f"Skipping dimension '{attr}' for tile {tile_key}")
                        pass
                
                # --- SAFETY LOGIC FOR RE-RUNS ---
                # Prevents data duplication if script is re-run without clearing output
                if tile_key not in initialized_tiles:
                    # First time writing this tile IN THIS RUN -> Overwrite ('w')
                    # This erases any leftover data from previous failed/interrupted runs
                    mode = 'w'
                    initialized_tiles.add(tile_key)
                else:
                    # Subsequent chunks IN SAME RUN -> Append ('a')
                    mode = 'a'
                
                # Write (use appropriate method based on mode)
                with laspy.open(output_file, mode=mode, header=tile_header) as writer:
                    if mode == 'w':
                        writer.write_points(tile_data)
                    else:  # mode == 'a'
                        writer.append_points(tile_data)
            
            tile_points.clear()
            
            progress = (points_processed / total_points) * 100
            logging.info(f"Progress: {points_processed:,}/{total_points:,} ({progress:.1f}%)")
    
    # Final cleanup check
    tile_count = 0
    for tile_key in initialized_tiles: # Only check tiles we actually touched
        path = tile_writers[tile_key]['path']
        if path.exists():
            with laspy.open(path) as f:
                if f.header.point_count > 0:
                    tile_count += 1
                else:
                    path.unlink()
    
    return tile_count


def main():
    """
    Main entry point for tiling script.
    Processes all LAS/LAZ files in data/01_raw/ directory.
    """
    raw_dir = Path("data/01_raw")
    output_dir = Path("data/01_raw_tiles")
    
    # Support both extensions
    raw_files = list(raw_dir.glob("*.laz")) + list(raw_dir.glob("*.las"))
    
    if not raw_files:
        logging.error(f"No input files found in {raw_dir}")
        exit(1)
        
    logging.info("=" * 60)
    logging.info(f"🚀 Processing {len(raw_files)} files (DENSE point clouds)")
    logging.info("🔒 SAFE MODE: Existing tiles will be overwritten (prevents duplication)")
    logging.info("📦 Output format: LAZ 1.4 (optimal compression for dense data)")
    logging.info("=" * 60)
    
    total_tiles = 0
    for input_file in raw_files:
        tiles = create_spatial_tiles(
            input_file, 
            output_dir,
            tile_size=100, 
            overlap=15, 
            chunk_size=5_000_000
        )
        total_tiles += tiles
    
    logging.info("=" * 60)
    logging.info(f"✅ DONE: {total_tiles} tiles created in {output_dir}")
    logging.info("📊 Next step: Run EDA or denoise pipeline")
    logging.info("🔍 Tiling report written to data/06_reporting/tiling_report.json (used as DVC sentinel)")
    logging.info("=" * 60)

    report_path = Path("data/06_reporting/tiling_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w") as f:
        json.dump(
            {
                "files_processed": len(raw_files),
                "total_tiles": total_tiles,
                "output_dir": str(output_dir),
            },
            f,
            indent=2,
        )
    logging.info(f"Report written to {report_path}")

    return total_tiles


if __name__ == "__main__":
    main()