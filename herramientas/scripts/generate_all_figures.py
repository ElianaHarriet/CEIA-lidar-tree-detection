#!/usr/bin/env python3
"""
Generador maestro de todas las figuras y visualizaciones del pipeline LiDAR.

Este script regenera todas las figuras y visualizaciones del pipeline:
- EDA (spatial_coverage, height_distributions, density_comparison)
- Segmentación (CHM, VWF, watershed, 3D)
- Modelado (SHAP, confusion matrices, feature importance)
- Error analysis (error_map, scatter, species errors)
- Modelado (SHAP, confusion matrices, feature importance)

Uso:
    uv run python herramientas/scripts/generate_all_figures.py [--all] [--eda] [--segmentacion] [--modelado] [--errores] [--output-dir DIR]
"""

import argparse
import logging
import sys
import importlib.util
from pathlib import Path

# Configurar logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Función para importar módulos con nombres numéricos
def import_module_from_path(module_path: str, module_name: str):
    """Importa un módulo desde una ruta de archivo"""
    import importlib.util
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module

def import_pipeline_module(module_path: str, module_name: str):
    """Importa un módulo del pipeline forest_lidar_pipeline"""
    import importlib.util
    repo_root = Path(__file__).parent.parent.parent  # raíz del repo
    module_path = Path(__file__).parent.parent / "forest_lidar_pipeline" / module_path
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module

def run_eda_figures(output_dir: Path):
    """Genera figuras de EDA: spatial_coverage, height_distributions, density_comparison"""
    logger.info("Generando figuras EDA...")
    
    # Usar el módulo eda_spatial existente
    try:
        import importlib.util
        repo_root = Path(__file__).parent.parent.parent
        module_path = Path(__file__).parent.parent / "forest_lidar_pipeline" / "steps/01_ingestion/eda_spatial.py"
        spec = importlib.util.spec_from_file_location("eda_spatial", module_path)
        eda_spatial = importlib.util.module_from_spec(spec)
        sys.modules["eda_spatial"] = eda_spatial
        spec.loader.exec_module(eda_spatial)
        eda_spatial.main()
        logger.info("EDA figures generated via eda_spatial_main")
    except Exception as e:
        logger.error(f"Error generating EDA figures: {e}")

def run_segmentation_figures(output_dir: Path):
    """Genera figuras de segmentación: CHM, VWF, watershed, 3D"""
    logger.info("Generando figuras de segmentación...")
    
    try:
        # Usar el módulo de segmentación existente
        import importlib.util
        module_path = Path(__file__).parent.parent.parent / "forest_lidar_pipeline" / "steps/05_segmentation/segment_trees.py"
        spec = importlib.util.spec_from_file_location("segment_trees", module_path)
        segment_trees = importlib.util.module_from_spec(spec)
        sys.modules["segment_trees"] = segment_trees
        spec.loader.exec_module(segment_trees)
        segment_trees.main()
        logger.info("Segmentation figures generated")
    except Exception as e:
        logger.error(f"Error generating segmentation figures: {e}")

def run_eda_figures(output_dir: Path):
    """Genera figuras de EDA: spatial_coverage, height_distributions, density_comparison"""
    logger.info("Generando figuras EDA...")
    
    try:
        import importlib.util
        module_path = Path(__file__).parent.parent.parent / "forest_lidar_pipeline" / "steps/01_ingestion/eda_spatial.py"
        spec = importlib.util.spec_from_file_location("eda_spatial", module_path)
        eda_spatial = importlib.util.module_from_spec(spec)
        sys.modules["eda_spatial"] = eda_spatial
        spec.loader.exec_module(eda_spatial)
        eda_spatial.main()
        logger.info("EDA figures generated via eda_spatial_main")
    except Exception as e:
        logger.error(f"Error generating EDA figures: {e}")

def run_segmentation_figures(output_dir: Path):
    """Genera figuras de segmentación: CHM, VWF, watershed, 3D"""
    logger.info("Generando figuras de segmentación...")
    
    try:
        import importlib.util
        module_path = Path(__file__).parent.parent.parent / "forest_lidar_pipeline" / "steps/05_segmentation/segment_trees.py"
        spec = importlib.util.spec_from_file_location("segment_trees", module_path)
        segment_trees = importlib.util.module_from_spec(spec)
        sys.modules["segment_trees"] = segment_trees
        spec.loader.exec_module(sys.modules["segment_trees"])
        sys.modules["segment_trees"].main()
        logger.info("Segmentation figures generated")
    except Exception as e:
        logger.error(f"Error generating segmentation figures: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Generador maestro de visualizaciones y figuras del pipeline LiDAR",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos de uso:
  uv run python herramientas/scripts/generate_all_figures.py --all
  uv run python herramientas/scripts/generate_all_figures.py --eda
  uv run python herramientas/scripts/generate_all_figures.py --modelado
  uv run python herramientas/scripts/generate_all_figures.py --errores
  uv run python herramientas/scripts/generate_all_figures.py --output-dir /ruta/salida
        """
    )
    
    parser.add_argument("--all", action="store_true", help="Regenerar TODAS las figuras")
    parser.add_argument("--eda", action="store_true", help="Solo figuras EDA")
    parser.add_argument("--segmentacion", action="store_true", help="Solo segmentación")
    parser.add_argument("--modelado", action="store_true", help="Solo modelado (SHAP, confusion)")
    parser.add_argument("--errores", action="store_true", help="Solo análisis de errores")
    parser.add_argument("--output-dir", default="data/06_reporting", help="Directorio de salida")
    
    args = parser.parse_args()
    
    output_dir = Path(args.output_dir)
    
    if args.all:
        run_all_figures(Path(args.output_dir))
    elif args.eda:
        run_eda_figures(Path(args.output_dir))
    elif args.segmentacion:
        run_segmentation_figures(Path(args.output_dir))
    elif args.modelado:
        run_model_figures(Path(args.output_dir))
    elif args.errores:
        run_error_figures(Path(args.output_dir))
    else:
        # Por defecto, todo
        run_all_figures(Path(args.output_dir))


if __name__ == "__main__":
    main()