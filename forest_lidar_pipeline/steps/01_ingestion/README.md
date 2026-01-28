# Módulo de Ingestión de Datos LiDAR

Este módulo contiene los scripts para procesar y analizar datos LiDAR masivos de forma eficiente.

## Componentes

### 1. Tiling (`tiling.py`)

**Propósito**: Divide archivos LAZ masivos en tiles espaciales manejables de 100m x 100m.

**Características**:
- ✅ Procesamiento por chunks para archivos gigantes (millones de puntos)
- ✅ Tiles con overlap configurable para evitar pérdida de información en bordes
- ✅ Formato LAZ comprimido (LAS 1.4)
- ✅ Nombres descriptivos: `{original_name}_tile_{x}_{y}.laz`
- ✅ Manejo de memoria eficiente

**Uso**:
```bash
uv run python steps/01_ingestion/tiling.py
```

**Tests**: 33 tests | 94% cobertura
- Tests unitarios de índices de tiles
- Tests de integración de procesamiento completo
- Property-based tests con Hypothesis
- Tests de performance y casos edge

---

### 2. EDA Espacial (`eda_spatial.py`)

**Propósito**: Analiza la calidad de los tiles generados para determinar cuáles son aptos para entrenamiento.

**Métricas Calculadas**:

#### Densidad de Puntos
- Puntos por m² para cada tile
- Umbral mínimo: 1 punto/m²

#### Distribución de Alturas
- Histograma de 20 bins
- Media, desviación estándar
- Percentiles (10, 25, 50, 75, 90)
- Detección de estructura de vegetación (altura media > 2m)

#### Gaps Espaciales
- División en grilla de 10m x 10m
- Conteo de celdas vacías
- Ratio de cobertura espacial
- Umbral mínimo: 80% de cobertura

#### Flags de Calidad
- ✅ Densidad suficiente (≥ 1 pt/m²)
- ✅ Cantidad de puntos suficiente (≥ 1000 pts)
- ✅ Presencia de vegetación (altura media > 2m)
- ✅ Buena cobertura (≥ 80%)
- ✅ Variación de altura (std > 1m)

**Salida**: JSON estructurado en `data/06_reporting/eda_report.json`

**Uso**:
```bash
uv run python steps/01_ingestion/eda_spatial.py
```

**Tests**: 18 tests | 99% cobertura
- Tests de cálculo de métricas
- Tests de detección de gaps
- Tests de evaluación de calidad
- Tests de pipeline completo

---

### 3. Visualización (`scripts/python/visualize_eda_report.py`)

**Propósito**: Genera visualizaciones interpretables del reporte EDA.

**Gráficos Generados**:

1. **Comparación de Densidad** (`density_comparison.png`)
   - Gráfico de barras con densidad por tile
   - Colores según pasan/no pasan calidad
   - Línea de referencia de densidad mínima

2. **Distribución de Alturas** (`height_distributions.png`)
   - Histogramas por tile
   - Líneas de media y mediana
   - Estadísticas de altura

3. **Cobertura Espacial** (`spatial_coverage.png`)
   - Gráficos de torta por tile
   - Ratio de celdas con datos vs vacías

4. **Resumen de Calidad** (`quality_summary.png`)
   - Panel consolidado con:
     - Estado general de tiles
     - Estadísticas de densidad
     - Matriz de flags de calidad
     - Distribución de puntos

5. **Reporte de Texto** (`eda_summary.txt`)
   - Reporte legible con todas las métricas
   - Detalle completo por tile

**Uso**:
```bash
uv run python scripts/python/visualize_eda_report.py
```

**Salida**: `outputs/figures/`

---

## Resultados del Análisis

### Dataset Actual (4 tiles)

**Estadísticas Globales**:
- Total de puntos: **8,065,151**
- Tiles analizados: **4**
- Tiles que pasan calidad: **4 (100%)**

**Densidad**:
- Rango: 22.24 - 694.65 puntos/m²
- Media: 349.41 puntos/m²
- Mediana: 340.37 puntos/m²

**Observaciones**:
- ✅ Todos los tiles tienen densidad suficiente
- ✅ Cobertura espacial 100% en todos los tiles
- ⚠️ Tiles "Pasto" tienen baja altura (< 1.5m) - no detectan vegetación
- ✅ Tiles "Taller UNJu" muestran estructura de bosque clara

---

## Pipeline DVC

El módulo está integrado con DVC para reproducibilidad:

```yaml
stages:
  tiling:
    cmd: uv run python steps/01_ingestion/tiling.py
    deps:
      - data/01_raw/
    outs:
      - data/01_raw_tiles/

  eda:
    cmd: uv run python steps/01_ingestion/eda_spatial.py
    deps:
      - data/01_raw_tiles/
    outs:
      - data/06_reporting/eda_report.json
```

---

## Próximos Pasos

1. **Denoise** (`denoise_data.py`): 
   - Remover outliers
   - Normalizar alturas respecto al suelo

2. **Feature Engineering**:
   - Extracción de características geométricas
   - Voxelización

3. **Segmentación de Árboles**:
   - Detección de copas individuales
   - Extracción de nubes de puntos por árbol

---

## Configuración

Parámetros en `params.yaml`:

```yaml
ingest:
  tile_size: 100           # Tamaño del tile en metros
  overlap: 5               # Overlap entre tiles en metros
  output_format: "laz"     # Formato de salida
  chunk_size: 1000000      # Puntos por chunk
```

---

## Dependencias

```toml
[dependencies]
laspy[lazrs] = ">=2.6.1"
numpy = ">=2.4.1"
geopandas = ">=1.1.2"

[dev-dependencies]
pytest = ">=8.0.0"
pytest-cov = ">=6.0.0"
hypothesis = ">=6.100.0"
matplotlib = ">=3.10.8"
seaborn = ">=0.13.0"
```

---

## Autor

**Eliana Harriet**  
CEIA - Proyecto Final  
Detección de Especies Forestales con LiDAR + Deep Learning
