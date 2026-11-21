### DRAFT ###

"""
EDA Espacial: Análisis de calidad de tiles LiDAR.

Este módulo analiza los tiles generados para determinar su calidad y utilidad
para entrenamiento de modelos. Calcula densidad de puntos, distribución de alturas
y detecta gaps en la información.
"""
import laspy
import numpy as np
import json
from pathlib import Path
from typing import Dict, List, Tuple
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def calculate_height_histogram(z_values: np.ndarray, bins: int = 20) -> Dict:
    """
    Calcula el histograma de distribución de alturas.
    
    Args:
        z_values: Array con valores de altura (Z)
        bins: Número de bins para el histograma
        
    Returns:
        Dict con conteos por bin y límites de bins
    """
    hist, bin_edges = np.histogram(z_values, bins=bins)
    
    return {
        "bins": bin_edges.tolist(),
        "counts": hist.tolist(),
        "mean": float(np.mean(z_values)),
        "std": float(np.std(z_values)),
        "percentiles": {
            "p10": float(np.percentile(z_values, 10)),
            "p25": float(np.percentile(z_values, 25)),
            "p50": float(np.percentile(z_values, 50)),
            "p75": float(np.percentile(z_values, 75)),
            "p90": float(np.percentile(z_values, 90))
        }
    }


def detect_spatial_gaps(x_values: np.ndarray, y_values: np.ndarray, 
                        grid_resolution: float = 10.0) -> Dict:
    """
    Detecta gaps espaciales dividiendo el tile en una grilla y
    contando puntos por celda.
    
    Args:
        x_values: Coordenadas X de los puntos
        y_values: Coordenadas Y de los puntos
        grid_resolution: Tamaño de cada celda de la grilla en metros
        
    Returns:
        Dict con estadísticas de cobertura espacial
    """
    # Calcular límites
    x_min, x_max = x_values.min(), x_values.max()
    y_min, y_max = y_values.min(), y_values.max()
    
    # Crear grilla
    x_bins = int(np.ceil((x_max - x_min) / grid_resolution))
    y_bins = int(np.ceil((y_max - y_min) / grid_resolution))
    
    # Histograma 2D para contar puntos por celda
    hist_2d, _, _ = np.histogram2d(x_values, y_values, bins=[x_bins, y_bins])
    
    # Detectar celdas vacías
    empty_cells = np.sum(hist_2d == 0)
    total_cells = x_bins * y_bins
    coverage = 1 - (empty_cells / total_cells)
    
    # Estadísticas de densidad por celda
    non_empty_cells = hist_2d[hist_2d > 0]
    
    return {
        "grid_resolution_m": grid_resolution,
        "total_cells": int(total_cells),
        "empty_cells": int(empty_cells),
        "coverage_ratio": float(coverage),
        "points_per_cell": {
            "min": float(non_empty_cells.min()) if len(non_empty_cells) > 0 else 0,
            "max": float(non_empty_cells.max()) if len(non_empty_cells) > 0 else 0,
            "mean": float(non_empty_cells.mean()) if len(non_empty_cells) > 0 else 0,
            "std": float(non_empty_cells.std()) if len(non_empty_cells) > 0 else 0
        }
    }


def analyze_tile(tile_path: Path, tile_size: float = 100.0) -> Dict:
    """
    Analiza un tile individual y calcula métricas de calidad.
    
    Args:
        tile_path: Ruta al archivo .laz del tile
        tile_size: Tamaño del tile en metros (default 100m)
        
    Returns:
        Dict con todas las métricas del tile
    """
    logger.info(f"Analizando tile: {tile_path.name}")
    
    try:
        with laspy.open(tile_path) as f:
            # Leer header para estadísticas básicas
            header = f.header
            point_count = header.point_count
            
            # Estadísticas básicas sin cargar todos los puntos
            basic_stats = {
                "file": tile_path.name,
                "point_count": int(point_count),
                "bounds": {
                    "x_min": float(header.x_min),
                    "x_max": float(header.x_max),
                    "y_min": float(header.y_min),
                    "y_max": float(header.y_max),
                    "z_min": float(header.z_min),
                    "z_max": float(header.z_max)
                }
            }
            
            # Calcular área real del tile
            x_range = header.x_max - header.x_min
            y_range = header.y_max - header.y_min
            area = x_range * y_range
            
            # Densidad de puntos
            density = point_count / area if area > 0 else 0
            basic_stats["density_points_per_sqm"] = float(density)
            basic_stats["area_sqm"] = float(area)
            
            # Si el tile es muy pequeño, no cargamos todos los puntos
            if point_count == 0:
                logger.warning(f"Tile {tile_path.name} está vacío")
                basic_stats["status"] = "empty"
                basic_stats["height_distribution"] = None
                basic_stats["spatial_gaps"] = None
                return basic_stats
            
            # Leer puntos para análisis detallado
            las = f.read()
            x = las.x
            y = las.y
            z = las.z
            
            # Distribución de alturas
            height_dist = calculate_height_histogram(z)
            basic_stats["height_distribution"] = height_dist
            
            # Detección de gaps espaciales
            spatial_gaps = detect_spatial_gaps(x, y, grid_resolution=10.0)
            basic_stats["spatial_gaps"] = spatial_gaps
            
            # Evaluación de calidad del tile
            basic_stats["quality_flags"] = evaluate_tile_quality(
                point_count, density, height_dist, spatial_gaps
            )
            
            return basic_stats
            
    except Exception as e:
        logger.error(f"Error analizando {tile_path.name}: {e}")
        return {
            "file": tile_path.name,
            "status": "error",
            "error_message": str(e)
        }


def evaluate_tile_quality(point_count: int, density: float, 
                         height_dist: Dict, spatial_gaps: Dict) -> Dict:
    """
    Evalúa la calidad del tile basándose en umbrales predefinidos.
    
    Args:
        point_count: Número total de puntos
        density: Densidad de puntos por m²
        height_dist: Distribución de alturas
        spatial_gaps: Información de gaps espaciales
        
    Returns:
        Dict con flags de calidad
    """
    flags = {
        "sufficient_density": bool(density >= 1.0),  # Al menos 1 punto/m²
        "sufficient_points": bool(point_count >= 1000),  # Mínimo 1000 puntos
        "has_vegetation": bool(height_dist["mean"] > 2.0),  # Altura promedio > 2m
        "good_coverage": bool(spatial_gaps["coverage_ratio"] >= 0.8),  # 80% cobertura
        "height_variation": bool(height_dist["std"] > 1.0)  # Variación > 1m
    }
    
    # Evaluación global
    flags["passes_quality_check"] = bool(all([
        flags["sufficient_density"],
        flags["sufficient_points"],
        flags["good_coverage"]
    ]))
    
    return flags


def run_eda_pipeline(input_dir: Path, output_dir: Path) -> None:
    """
    Ejecuta el análisis EDA en todos los tiles y genera el reporte.
    
    Args:
        input_dir: Directorio con los tiles (.laz)
        output_dir: Directorio donde guardar el reporte
    """
    logger.info("=== Iniciando EDA Espacial ===")
    
    # Buscar todos los archivos .laz
    tile_files = sorted(input_dir.glob("*.laz"))
    
    if not tile_files:
        logger.warning(f"No se encontraron archivos .laz en {input_dir}")
        return
    
    logger.info(f"Encontrados {len(tile_files)} tiles para analizar")
    
    # Analizar cada tile
    results = []
    for tile_path in tile_files:
        result = analyze_tile(tile_path)
        results.append(result)
    
    # Generar reporte consolidado
    report = generate_consolidated_report(results)
    
    # Guardar reporte
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / "eda_report.json"
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    logger.info(f"Reporte guardado en: {output_file}")
    logger.info(f"Tiles analizados: {len(results)}")
    logger.info(f"Tiles con calidad suficiente: {report['summary']['tiles_passing_quality']}")


def generate_consolidated_report(results: List[Dict]) -> Dict:
    """
    Genera un reporte consolidado con estadísticas globales.
    
    Args:
        results: Lista de resultados individuales por tile
        
    Returns:
        Dict con reporte consolidado
    """
    valid_results = [r for r in results if r.get("status") != "error" 
                     and r.get("status") != "empty"]
    
    # Estadísticas globales
    total_points = sum(r["point_count"] for r in valid_results)
    densities = [r["density_points_per_sqm"] for r in valid_results]
    
    tiles_passing = sum(
        1 for r in valid_results 
        if r.get("quality_flags", {}).get("passes_quality_check", False)
    )
    
    summary = {
        "total_tiles": len(results),
        "valid_tiles": len(valid_results),
        "empty_tiles": sum(1 for r in results if r.get("status") == "empty"),
        "error_tiles": sum(1 for r in results if r.get("status") == "error"),
        "tiles_passing_quality": tiles_passing,
        "total_points": int(total_points),
        "density_statistics": {
            "min": float(min(densities)) if densities else 0,
            "max": float(max(densities)) if densities else 0,
            "mean": float(np.mean(densities)) if densities else 0,
            "median": float(np.median(densities)) if densities else 0
        }
    }
    
    return {
        "summary": summary,
        "tiles": results,
        # Sin marca de tiempo: el directorio de trabajo cambia segun donde se
        # corre el pipeline, y eso hacia que el hash del artefacto cambiara
        # siempre y la etapa nunca quedara al dia.
    }


def main():
    """Punto de entrada principal del script."""
    # Rutas relativas al root del proyecto
    project_root = Path(__file__).parent.parent.parent
    input_dir = project_root / "data" / "01_raw_tiles"
    output_dir = project_root / "data" / "06_reporting"
    
    run_eda_pipeline(input_dir, output_dir)


if __name__ == "__main__":
    main()