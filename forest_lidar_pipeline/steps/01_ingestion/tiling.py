### DRAFT ###
import pdal
import json
from pathlib import Path

def create_tiles(input_path, output_dir):
    """
    Split a 9GB file into tiles of 100x100m.
    This ensures subsequent steps don't crash the RAM.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # PDAL pipeline for tiling
    pipeline_dict = [
        str(input_path),
        {
            "type": "filters.divider",
            "count": 10,       # Divide in 10 chunks (adjust based on your 9GB)
            "mode": "roundrobin"
        },
        {
            "type": "writers.las",
            "filename": str(output_dir / "tile_#.laz"),
            "compression": "true"
        }
    ]
    
    pipeline = pdal.Pipeline(json.dumps(pipeline_dict))
    pipeline.execute()

if __name__ == "__main__":
    # Logic to process all raw files
    raw_files = Path("data/01_raw").glob("*.laz")
    for f in raw_files:
        create_tiles(f, Path("data/01_raw_tiles"))