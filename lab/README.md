# CEIA Proyecto Final - LIDAR Data Analysis

This project contains R scripts for analyzing LIDAR data from the UNJu workshop.

## Environment Management

This project uses **renv** (R's environment manager, similar to Python's virtualenv/venv) to manage R package dependencies. This ensures reproducibility and isolates project dependencies.

### Key Concepts (for Python users)

| Python | R equivalent |
|--------|--------------|
| `venv` / `virtualenv` | `renv` |
| `pip` | R's built-in `install.packages()` or `renv::install()` |
| `uv` | No direct equivalent (renv is simpler) |
| `requirements.txt` | `renv.lock` |
| `pip install -r requirements.txt` | `renv::restore()` |
| `pip freeze > requirements.txt` | `renv::snapshot()` |

## Setup Instructions

### Prerequisites
- R (v4.5.2) - Installed via Homebrew
- System dependencies (already installed):
  - udunits
  - gdal, proj, geos

### Getting Started

1. **Open R in this project directory:**
   ```bash
   cd /Users/elianah/code/CEIA/CEIA-proyecto_final
   R
   ```

2. **Restore the project environment:**
   ```r
   renv::restore()
   ```
   This will install all required packages in the project-local library.

### Common renv Commands

```r
# Check project status
renv::status()

# Install a new package
renv::install("package_name")

# Update lockfile after installing packages
renv::snapshot()

# Restore packages from lockfile
renv::restore()

# Update all packages
renv::update()

# Deactivate renv (use global library)
renv::deactivate()

# Reactivate renv
renv::activate()
```

## Running the Analysis

The main script is located at: `demo/Algoritmo A.R - Taller UNJu.R`

**Important:** Before running, ensure you have the LIDAR data file:
- `demo/Taller UNJu.las`

### Run the script:

**Option 1: From R console**
```r
source("demo/Algoritmo A.R - Taller UNJu.R")
```

**Option 2: From command line**
```bash
Rscript "demo/Algoritmo A.R - Taller UNJu.R"
```

## Installed Packages

This project uses the following R packages:
- **lidR** - LIDAR data processing
- **rgl** - 3D visualization
- **ggplot2** - Data visualization
- **sf** - Spatial features
- **terra** - Spatial data analysis
- **smoothr** - Spatial data smoothing
- **RCSF** - Cloth Simulation Filter

All packages are managed by renv and installed in `renv/library/`.

## Project Structure

```
.
├── demo/
│   ├── Algoritmo A.R - Taller UNJu.R  # Main analysis script
│   └── Taller UNJu.las                # LIDAR data file
├── renv/                               # renv directory (local packages)
├── renv.lock                           # Package versions lockfile
├── .Rprofile                          # renv activation script
└── README.md                          # This file
```

## Notes

- The script has been updated to use local paths (no longer hardcoded Windows paths)
- `readALSLAS` was changed to `readLAS` (correct function name)
- Package installation commands are commented out since renv manages dependencies
- The working directory is set to the `demo/` folder

## Troubleshooting

**Q: Packages not found?**
```r
renv::restore()
```

**Q: Want to use global R packages instead?**
```r
renv::deactivate()
```

**Q: Need to add a new package?**
```r
renv::install("package_name")
renv::snapshot()  # Save to lockfile
```

**Q: Project out of sync?**
```r
renv::status()  # Check what's different
renv::snapshot()  # Update lockfile with current packages
```
