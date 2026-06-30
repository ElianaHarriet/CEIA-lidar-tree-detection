# Detección de Árboles con LiDAR — CEIA

Pipeline de ingesta, procesamiento, segmentación y análisis de datos LiDAR para detección individual de árboles a partir de vuelos aerotransportados.

---

## ¿Qué hace este proyecto?

Este repositorio toma una nube de puntos LiDAR de un vuelo aéreo y la procesa automáticamente hasta obtener:

- **Mapa de árboles individuales** con ubicación (coordenadas) y tamaño de copa
- **Modelo digital de terreno** (DTM) y **modelo digital de superficie** (DSM)
- **Altura normalizada** de cada punto sobre el suelo
- **Tabla resumen** del sitio: cantidad de árboles, densidad por hectárea, cobertura de copas
- **Archivos** listos para modelado (`tree_features.parquet` con 24 variables estructurales, `tree_features_with_rgb.parquet` con 108 variables estructurales + RGB por árbol)

---

## ¿Dónde se guardan los resultados?

Todos los reportes y productos finales se generan dentro de `forest_lidar_pipeline/data/`:

| Carpeta/Archivo | ¿Qué contiene? |
|---|---|
| `data/06_reporting/` | Todos los reportes JSON, la tabla resumen (`site_summary_table.csv`), el GeoPackage con árboles (`trees.gpkg`) |
| `data/04_features/` | Archivos procesados: tiles normalizados, DTM/DSM, segmentación, features por árbol (`tree_features.parquet`) |
| `forest_lidar_pipeline/outputs/figures/` | Figuras y visualizaciones |
| `data/04_features/tree_features.parquet` | Dataset con 29 variables estructurales por árbol, listo para ML |
| `data/04_features/tree_features_with_rgb.parquet` | Dataset con 108 variables (estructurales + RGB extendido), listo para ML multi-modal |

### Reportes principales (`data/06_reporting/`)

- **`trees.gpkg`** — Capa GIS con la ubicación y copa de cada árbol detectado (2.442 árboles)
- **`site_summary_table.csv`** — Tabla con densidad, cobertura y conteo del sitio
- **`segmentation_validation_report.json`** — Precisión del detector contra datos de campo (F1=0.81)
- **`features_dictionary.yaml`** — Diccionario con todas las variables calculadas por árbol

---

## ¿Cómo ejecutarlo? (para no técnicos)

### Requisitos previos

Necesitás tener instalado en tu computadora:

1. **Python 3.11**
2. **uv** — gestor de paquetes (similar a pip pero más rápido). Instalación:
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```
3. **Git** — para clonar el repositorio

### Paso a paso

```bash
# 1. Clonar el repositorio
git clone <url-del-repo>
cd CEIA-proyecto_final

# 2. Ir a la carpeta del pipeline
cd forest_lidar_pipeline

# 3. Instalar dependencias (se descargan ~30 librerías)
uv sync --all-groups

# 4. Ejecutar todo el pipeline
uv run dvc repro
```

### ¿Cuánto tarda?

Depende de tu computadora. El dataset de referencia tiene **131 millones de puntos** (~4.5 GB). En una computadora moderna puede llevar entre **30 y 90 minutos** completar el pipeline completo.

### ¿Qué esperar?

1. La terminal va mostrando el progreso de cada etapa (18 etapas en total, la búsqueda de hiperparámetros `param_sweep` queda afuera por estar congelada)
2. Los reportes se generan incrementalmente en `data/06_reporting/`
3. Si el pipeline ya se ejecutó antes y no hubo cambios, solo muestra "Everything is up to date"
4. Al finalizar, vas a tener todos los archivos listos en `data/06_reporting/` y `data/04_features/`

### Comandos útiles

| Comando | Qué hace |
|---|---|
| `uv run dvc status` | Muestra qué etapas están pendientes o desactualizadas |
| `uv run dvc dag` | Muestra el diagrama del pipeline |
| `make test` | Ejecuta las pruebas automatizadas |
| `uv run dvc repro --dry` | Muestra qué se ejecutaría sin correrlo |

---

## Documentación técnica detallada

- **Operativa del pipeline**: [`forest_lidar_pipeline/README.md`](forest_lidar_pipeline/README.md) — instalación, configuración, troubleshooting
- **Memoria técnica del proyecto**: [`docs/README.md`](docs/README.md) — metodología, decisiones de diseño, resultados por etapa (base para la tesis)

---

## Dataset de referencia

- **Vuelo**: IA_LIDAR_Data_001.las, ~4.5 GB, 131M puntos
- **Etiquetas de campo**: 47 copas (Copa.shp) y 48 puntos (Arboles.shp)
- **CRS**: EPSG:5346 (POSGAR 2007 / Argentina 5)
- **Resultados**: 2.442 árboles detectados, ~60 ind/ha, F1=0.81
