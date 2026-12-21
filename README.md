# Detección de Árboles con LiDAR — CEIA

> **Wiki publicada en GitHub Pages:** https://elianaharriet.github.io/CEIA-lidar-tree-detection/ — guía para clonar, reproducir y adaptar el pipeline sin depender del equipo original.

Pipeline de ingesta, procesamiento, segmentación y análisis de datos LiDAR para detección individual de árboles a partir de vuelos aerotransportados.

> **Partes del Trabajo Final CEIA:** [planificación](https://github.com/ElianaHarriet/CEIA-gestion_de_proyectos) · **proyecto (este repo)** · [memoria y presentación final](https://github.com/ElianaHarriet/CEIA-taller-de-trabajo-final)

---

## ¿Qué hace este proyecto?

Este repositorio toma una nube de puntos LiDAR de un vuelo aéreo y la procesa automáticamente hasta obtener:

- **Mapa de árboles individuales** con ubicación (coordenadas) y tamaño de copa
- **Modelo digital de terreno** (DTM) y **modelo digital de superficie** (DSM)
- **Altura normalizada** de cada punto sobre el suelo
- **Tabla resumen** del sitio: cantidad de árboles, densidad por hectárea, cobertura de copas
- **Archivos** listos para modelado (`tree_features.parquet` con 27 variables estructurales, `tree_features_with_rgb.parquet` con 111 variables estructurales + RGB por árbol)

---

## ¿Dónde se guardan los resultados?

Todos los reportes y productos finales se generan dentro de `forest_lidar_pipeline/data/`:

| Carpeta/Archivo | ¿Qué contiene? |
|---|---|
| `data/06_reporting/` | Todos los reportes JSON, la tabla resumen (`site_summary_table.csv`), el GeoPackage con árboles (`trees.gpkg`) |
| `data/04_features/` | Archivos procesados: tiles normalizados, DTM/DSM, segmentación, features por árbol (`tree_features.parquet`) |
| `forest_lidar_pipeline/outputs/figures/` | Figuras y visualizaciones |
| `data/04_features/tree_features.parquet` | Dataset con 27 variables estructurales por árbol (29 columnas con `treeID` y `qc_flag`), listo para ML |
| `data/04_features/tree_features_with_rgb.parquet` | Dataset con 111 variables (estructurales + RGB extendido, 113 columnas), listo para ML multi-modal |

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

Depende de tu computadora. El dataset de referencia tiene **131 millones de puntos** (~4.5 GB). Tiempo medido en ejecución completa del 10 de septiembre de 2026 con 131 millones de puntos. El pipeline completo demora varias horas con ajuste de hiperparámetros. La ejecución incremental sin ajuste es de 30 a 90 minutos.

### ¿Qué esperar?

1. La terminal va mostrando el progreso de cada etapa (57 etapas en total; el ajuste de hiperparámetros ya no es una etapa: es la herramienta `make tune`)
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

## Demo

Video de la demo del pipeline (4:10): [ver en Google Drive](https://drive.google.com/drive/folders/1Z7rzv4nJU8LgPOCYvlwGx-qxy4DBOp1h?usp=sharing)

---

## Documentación técnica detallada

- **Onboarding (sin conocimientos técnicos)**: [`docs/onboarding.md`](docs/onboarding.md) — guía paso a paso de 8 etapas para usar la herramienta por primera vez: abrir el mapa, leer un árbol, sacar material para campo y qué significa cada número.
- **Operativa del pipeline**: [`forest_lidar_pipeline/README.md`](forest_lidar_pipeline/README.md) — instalación, configuración, troubleshooting
- **Memoria técnica del proyecto**: [`docs/README.md`](docs/README.md) — metodología, decisiones de diseño, resultados por etapa (base para la tesis)

---

## Dataset de referencia

- **Vuelo**: IA_LIDAR_Data_001.las, ~4.5 GB, 131M puntos
- **Etiquetas de campo**: 47 copas (Copa.shp) y 48 puntos (Arboles.shp)
- **CRS**: EPSG:5346 (POSGAR 2007 / Argentina 4, faja 4)
- **Resultados**: 2.442 árboles detectados, 44,14 ind/ha, F1=0.81

---

## Estructura del repositorio — dónde está lo canónico

`INTA` (`LSE`/`Yuto`) puede clonar y operar sin historia previa — **canónico es `forest_lidar_pipeline/`** (`AGENTS.md` working dir):

| Ruta | Canónico | Legado / notas |
|---|---|---|
| `forest_lidar_pipeline/data/` | **sí** `01_raw 01_raw_tiles 04_features 06_reporting` `dvc.yaml 57 stages` | único con `dvc repro` |
| `data/` raíz `4.4G` | no | copia exploratoria pre-pipeline `1 LIDAR - preliminary data` + `0 demo` — **ignorado por `.gitignore:62`** |
| `lab/ 995M` | no | exploración `R/renv` pre-`forest_lidar_pipeline/steps` — **no copiar**, solo referencia |
| `outputs/` raíz `0B` | no | vacío; figuras reales en `forest_lidar_pipeline/outputs/figures/ 11 PNG` + `data/06_reporting/figures/` |
| `results_from_mendieta/ 20M` | no | binarios GPU ya integrados `pointnet_results` — **ignorado `.gitignore:102`** `prune` tras `dvc commit` |
| `docs/` | **sí wiki con Sphinx** | fuente `md` con `Sphinx` y `furo` `search es` `GitHub Pages` |
| `forest_lidar_pipeline/` | **sí solo código** | `steps/ 62 .py` `tests/ 58` `config/taxonomy.yaml grupo 23/15` `params.yaml 7.0m` |

> `data/` y `lab/` se dejan físicos por `git history` (`git log --follow` intacto) — wiki explica lo canónico para autonomía `INTA` (`modificar`, `repro`, `ceder a 3ros`).
> Limpiar local: `find . -name .DS_Store -delete` `rm -rf forest_lidar_pipeline/htmlcov .coverage` (ya `gitignored`).
