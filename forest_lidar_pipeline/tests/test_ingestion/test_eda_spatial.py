"""
Tests para el módulo de EDA espacial.
"""
import pytest
import numpy as np
import json
from pathlib import Path

# Import usando importlib para manejar nombres con números
import importlib.util
import sys

# Cargar el módulo dinámicamente
spec = importlib.util.spec_from_file_location(
    "eda_spatial",
    Path(__file__).parent.parent.parent / "steps" / "01_ingestion" / "eda_spatial.py"
)
eda_spatial = importlib.util.module_from_spec(spec)
sys.modules["eda_spatial"] = eda_spatial
spec.loader.exec_module(eda_spatial)

# Importar funciones del módulo
calculate_height_histogram = eda_spatial.calculate_height_histogram
detect_spatial_gaps = eda_spatial.detect_spatial_gaps
analyze_tile = eda_spatial.analyze_tile
evaluate_tile_quality = eda_spatial.evaluate_tile_quality
generate_consolidated_report = eda_spatial.generate_consolidated_report


class TestHeightHistogram:
    """Tests para el cálculo de histogramas de altura."""
    
    def test_histogram_basic_stats(self):
        """Verifica que el histograma calcule estadísticas básicas correctamente."""
        z_values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        result = calculate_height_histogram(z_values, bins=5)
        
        assert "bins" in result
        assert "counts" in result
        assert "mean" in result
        assert "std" in result
        assert "percentiles" in result
        
        # Verificar media
        assert result["mean"] == pytest.approx(3.0, rel=0.01)
    
    def test_histogram_percentiles(self):
        """Verifica el cálculo de percentiles."""
        z_values = np.arange(0, 100, 1.0)  # 0 a 99
        result = calculate_height_histogram(z_values)
        
        assert result["percentiles"]["p50"] == pytest.approx(49.5, rel=0.1)
        assert result["percentiles"]["p10"] < result["percentiles"]["p90"]
    
    def test_histogram_with_single_value(self):
        """Verifica comportamiento con un solo valor."""
        z_values = np.array([5.0])
        result = calculate_height_histogram(z_values)
        
        assert result["mean"] == 5.0
        assert result["std"] == 0.0


class TestSpatialGaps:
    """Tests para la detección de gaps espaciales."""
    
    def test_perfect_coverage(self):
        """Verifica detección con cobertura completa."""
        # Crear una grilla uniforme de puntos
        x = np.repeat(np.arange(0, 100, 1), 100)
        y = np.tile(np.arange(0, 100, 1), 100)
        
        result = detect_spatial_gaps(x, y, grid_resolution=10.0)
        
        assert result["coverage_ratio"] == pytest.approx(1.0, rel=0.01)
        assert result["empty_cells"] == 0
    
    def test_partial_coverage(self):
        """Verifica detección con cobertura parcial."""
        # Crear puntos específicamente en solo 2 celdas de una grilla 10x10
        # Esto garantiza que habrá celdas vacías
        x = np.concatenate([
            np.random.uniform(0, 10, 200),   # Celda (0,0)
            np.random.uniform(90, 100, 200)   # Celda (9,9) - esquina opuesta
        ])
        y = np.concatenate([
            np.random.uniform(0, 10, 200),
            np.random.uniform(90, 100, 200)
        ])
        
        result = detect_spatial_gaps(x, y, grid_resolution=10.0)
        
        # Con puntos solo en 2 esquinas opuestas, debe haber muchas celdas vacías
        assert result["empty_cells"] > 0
        assert result["coverage_ratio"] < 1.0
        assert 0 < result["coverage_ratio"] <= 1.0
    
    def test_empty_area(self):
        """Verifica comportamiento con puntos concentrados en un área pequeña."""
        x = np.random.uniform(0, 10, 100)
        y = np.random.uniform(0, 10, 100)
        
        result = detect_spatial_gaps(x, y, grid_resolution=5.0)
        
        assert result["total_cells"] >= result["empty_cells"]
        assert 0 <= result["coverage_ratio"] <= 1.0


class TestQualityEvaluation:
    """Tests para la evaluación de calidad de tiles."""
    
    def test_high_quality_tile(self):
        """Verifica que un tile de alta calidad pase todas las verificaciones."""
        point_count = 50000
        density = 5.0
        height_dist = {
            "mean": 10.0,
            "std": 3.0
        }
        spatial_gaps = {
            "coverage_ratio": 0.95
        }
        
        result = evaluate_tile_quality(point_count, density, height_dist, spatial_gaps)
        
        assert result["passes_quality_check"] is True
        assert result["sufficient_density"] is True
        assert result["sufficient_points"] is True
        assert result["has_vegetation"] is True
        assert result["good_coverage"] is True
    
    def test_low_quality_tile(self):
        """Verifica que un tile de baja calidad falle las verificaciones."""
        point_count = 100
        density = 0.1
        height_dist = {
            "mean": 0.5,
            "std": 0.1
        }
        spatial_gaps = {
            "coverage_ratio": 0.3
        }
        
        result = evaluate_tile_quality(point_count, density, height_dist, spatial_gaps)
        
        assert result["passes_quality_check"] is False
        assert result["sufficient_density"] is False
        assert result["sufficient_points"] is False
    
    def test_partial_quality(self):
        """Verifica tile con algunas métricas buenas y otras malas."""
        point_count = 10000
        density = 2.0
        height_dist = {
            "mean": 5.0,
            "std": 2.0
        }
        spatial_gaps = {
            "coverage_ratio": 0.5  # Baja cobertura
        }
        
        result = evaluate_tile_quality(point_count, density, height_dist, spatial_gaps)
        
        assert result["sufficient_density"] is True
        assert result["sufficient_points"] is True
        assert result["good_coverage"] is False
        assert result["passes_quality_check"] is False


class TestConsolidatedReport:
    """Tests para la generación de reportes consolidados."""
    
    def test_report_with_valid_tiles(self):
        """Verifica generación de reporte con tiles válidos."""
        results = [
            {
                "file": "tile_001.laz",
                "point_count": 10000,
                "density_points_per_sqm": 2.0,
                "quality_flags": {"passes_quality_check": True}
            },
            {
                "file": "tile_002.laz",
                "point_count": 8000,
                "density_points_per_sqm": 1.5,
                "quality_flags": {"passes_quality_check": True}
            }
        ]
        
        report = generate_consolidated_report(results)
        
        assert report["summary"]["total_tiles"] == 2
        assert report["summary"]["valid_tiles"] == 2
        assert report["summary"]["tiles_passing_quality"] == 2
        assert report["summary"]["total_points"] == 18000
    
    def test_report_with_mixed_quality(self):
        """Verifica reporte con tiles de calidad mixta."""
        results = [
            {
                "file": "tile_good.laz",
                "point_count": 10000,
                "density_points_per_sqm": 2.0,
                "quality_flags": {"passes_quality_check": True}
            },
            {
                "file": "tile_bad.laz",
                "point_count": 100,
                "density_points_per_sqm": 0.1,
                "quality_flags": {"passes_quality_check": False}
            },
            {
                "file": "tile_empty.laz",
                "status": "empty",
                "point_count": 0
            }
        ]
        
        report = generate_consolidated_report(results)
        
        assert report["summary"]["total_tiles"] == 3
        assert report["summary"]["valid_tiles"] == 2
        assert report["summary"]["empty_tiles"] == 1
        assert report["summary"]["tiles_passing_quality"] == 1
    
    def test_report_statistics(self):
        """Verifica cálculo de estadísticas globales."""
        results = [
            {
                "file": "tile_001.laz",
                "point_count": 10000,
                "density_points_per_sqm": 1.0,
                "quality_flags": {"passes_quality_check": True}
            },
            {
                "file": "tile_002.laz",
                "point_count": 20000,
                "density_points_per_sqm": 3.0,
                "quality_flags": {"passes_quality_check": True}
            }
        ]
        
        report = generate_consolidated_report(results)
        stats = report["summary"]["density_statistics"]
        
        assert stats["min"] == 1.0
        assert stats["max"] == 3.0
        assert stats["mean"] == 2.0


class TestAnalyzeTileIntegration:
    """Tests de integración para analyze_tile."""
    
    def test_analyze_real_tile(self, sample_tile_path):
        """Verifica análisis de un tile real."""
        if not sample_tile_path.exists():
            pytest.skip("Tile de ejemplo no disponible")
        
        result = analyze_tile(sample_tile_path)
        
        # Verificar estructura del resultado
        assert "file" in result
        assert "point_count" in result
        assert "density_points_per_sqm" in result
        assert "height_distribution" in result
        assert "spatial_gaps" in result
        assert "quality_flags" in result
        
        # Verificar tipos
        assert isinstance(result["point_count"], int)
        assert isinstance(result["density_points_per_sqm"], float)
        assert result["point_count"] >= 0
    
    def test_analyze_empty_tile(self, tmp_path):
        """Verifica comportamiento con un tile vacío."""
        import laspy
        
        # Crear un tile vacío
        empty_tile = tmp_path / "empty.laz"
        header = laspy.LasHeader(point_format=0, version="1.2")
        header.x_min = 0
        header.x_max = 100
        header.y_min = 0
        header.y_max = 100
        header.z_min = 0
        header.z_max = 10
        
        with laspy.open(empty_tile, mode="w", header=header) as f:
            pass  # No escribir puntos
        
        result = analyze_tile(empty_tile)
        
        assert result["status"] == "empty"
        assert result["point_count"] == 0
        assert result["height_distribution"] is None
        assert result["spatial_gaps"] is None
    
    def test_analyze_invalid_file(self, tmp_path):
        """Verifica manejo de errores con archivo inválido."""
        invalid_file = tmp_path / "invalid.laz"
        invalid_file.write_text("not a valid LAZ file")
        
        result = analyze_tile(invalid_file)
        
        assert result["status"] == "error"
        assert "error_message" in result
        assert result["file"] == "invalid.laz"


class TestEdaPipeline:
    """Tests para el pipeline completo de EDA."""
    
    def test_run_eda_no_files(self, tmp_path, caplog):
        """Verifica comportamiento cuando no hay archivos .laz."""
        import logging
        from pathlib import Path
        
        input_dir = tmp_path / "empty_input"
        output_dir = tmp_path / "output"
        input_dir.mkdir()
        
        # Importar y ejecutar
        run_eda_pipeline = eda_spatial.run_eda_pipeline
        
        with caplog.at_level(logging.WARNING):
            run_eda_pipeline(input_dir, output_dir)
        
        assert "No se encontraron archivos" in caplog.text
    
    def test_run_eda_with_tiles(self, tmp_path):
        """Verifica pipeline completo con tiles válidos."""
        import laspy
        
        input_dir = tmp_path / "input"
        output_dir = tmp_path / "output"
        input_dir.mkdir()
        
        # Crear un tile simple
        tile_path = input_dir / "test_tile.laz"
        header = laspy.LasHeader(point_format=0, version="1.2")
        header.scales = [0.01, 0.01, 0.01]
        header.offsets = [0, 0, 0]
        
        with laspy.open(tile_path, mode="w", header=header) as f:
            # Crear puntos de prueba
            x = np.random.uniform(0, 100, 5000)
            y = np.random.uniform(0, 100, 5000)
            z = np.random.uniform(0, 20, 5000)
            
            las_data = laspy.ScaleAwarePointRecord.zeros(5000, header=header)
            las_data.x = x
            las_data.y = y
            las_data.z = z
            f.write_points(las_data)
        
        # Ejecutar pipeline
        run_eda_pipeline = eda_spatial.run_eda_pipeline
        run_eda_pipeline(input_dir, output_dir)
        
        # Verificar que se creó el reporte
        report_file = output_dir / "eda_report.json"
        assert report_file.exists()
        
        # Verificar contenido del reporte
        with open(report_file, 'r') as f:
            report = json.load(f)
        
        assert "summary" in report
        assert "tiles" in report
        assert report["summary"]["total_tiles"] == 1
        assert report["summary"]["valid_tiles"] == 1


class TestMain:
    """Tests para la función main."""
    
    def test_main_execution(self, monkeypatch, tmp_path):
        """Verifica que main ejecute correctamente."""
        # Mock de las rutas: main() usa las rutas reales del proyecto, asi que
        # sin esto el test escribe el reporte en data/06_reporting/ y pisa el
        # artefacto de la corrida.
        def mock_run_eda_pipeline(input_dir, output_dir):
            # Crear un reporte dummy
            output_dir.mkdir(parents=True, exist_ok=True)
            report_file = output_dir / "eda_report.json"
            report_file.write_text('{"summary": {"total_tiles": 0}}')

        monkeypatch.setattr(eda_spatial, "run_eda_pipeline", mock_run_eda_pipeline)
        # main() arma las rutas a partir de __file__ del modulo: hay que
        # desviarlo para que el reporte dummy no caiga en data/06_reporting/.
        monkeypatch.setattr(eda_spatial, "__file__",
                            str(tmp_path / "steps" / "01_ingestion" / "eda_spatial.py"))

        # Ejecutar main
        eda_spatial.main()

        # Verificar que se ejecutó (no hay errores)


@pytest.fixture
def sample_tile_path():
    """Fixture que retorna la ruta a un tile de ejemplo."""
    project_root = Path(__file__).parent.parent.parent
    tiles_dir = project_root / "data" / "01_raw_tiles"
    
    # Buscar el primer .laz disponible
    laz_files = list(tiles_dir.glob("*.laz"))
    
    if laz_files:
        return laz_files[0]
    else:
        return tiles_dir / "sample.laz"
