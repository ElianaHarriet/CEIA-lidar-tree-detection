# Análisis LIDAR - Python vs R

Este proyecto contiene análisis de datos LIDAR implementado tanto en R como en Python.

## Estructura del Proyecto

```
.
├── demo/
│   ├── Algoritmo A.R - Taller UNJu.R  # Script R (completo ✅)
│   └── Taller UNJu.las                # Datos LIDAR
├── analisis_lidar.ipynb               # Notebook Python (en desarrollo)
├── pyproject.toml                     # Dependencias Python (uv)
├── renv.lock                          # Dependencias R (renv)
└── README_python.md                   # Este archivo
```

## Python: Gestión de Dependencias con uv

### Instalación de uv

```bash
# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# O con Homebrew
brew install uv
```

### Uso de uv en este Proyecto

```bash
# 1. Sincronizar/instalar dependencias
uv sync --no-install-project

# 2. Activar el entorno virtual
source .venv/bin/activate

# 3. Ejecutar Jupyter
uv run jupyter lab

# O ejecutar el notebook directamente
uv run jupyter nbconvert --execute --to notebook analisis_lidar.ipynb
```

## Bibliotecas Python Equivalentes a R

| R Package | Python Equivalent | Propósito |
|-----------|-------------------|-----------|
| `lidR` | `laspy` + `scipy` | Lectura y procesamiento LIDAR |
| `rgl` | `matplotlib` + `plotly` | Visualización 3D |
| `ggplot2` | `matplotlib` + `seaborn` | Gráficos |
| `sf` | `geopandas` | Datos espaciales vectoriales |
| `terra` | `rasterio` | Datos raster |
| `RCSF` | Implementación manual | Clasificación de suelo (CSF) |

## Comparación: uv vs renv

### uv (Python)
```bash
# Instalar dependencias
uv sync

# Agregar nueva dependencia
uv add numpy

# Actualizar dependencias
uv sync --upgrade

# Ejecutar script
uv run python script.py
```

### renv (R)
```r
# Instalar dependencias
renv::restore()

# Agregar nueva dependencia
renv::install("package_name")
renv::snapshot()

# Actualizar dependencias
renv::update()
```

## Características del Notebook Python

El notebook `analisis_lidar.ipynb` incluye:

1. ✅ Carga de datos LAS con `laspy`
2. ✅ Decimación y filtrado de puntos
3. ✅ Visualización 2D con matplotlib
4. ✅ Clasificación simple de suelo
5. ⏳ Generación de DEM (en desarrollo)
6. ⏳ Normalización de puntos
7. ⏳ Modelo de Altura de Copa (CHM)
8. ⏳ Detección de árboles individuales
9. ⏳ Segmentación de copas

## Limitaciones del Enfoque Python

- **CSF Algorithm**: No hay implementación directa del algoritmo CSF (Cloth Simulation Filter) usado en R. Se usa un método alternativo más simple.
- **lidR Functions**: lidR tiene funciones muy especializadas para LIDAR forestal que no tienen equivalente exacto en Python.
- **Performance**: Para datasets muy grandes, lidR (C++) es más rápido que implementaciones puras en Python.

## Ventajas del Enfoque Python

- ✅ Mayor flexibilidad para personalización
- ✅ Integración con ecosistema científico Python (numpy, scipy, scikit-learn)
- ✅ Mejores herramientas de visualización interactiva (plotly)
- ✅ Más fácil integrar con machine learning
- ✅ uv es más rápido que renv

## Ejecutar el Análisis

### Con Python (uv)
```bash
cd /Users/elianah/code/CEIA/CEIA-proyecto_final
uv sync --no-install-project
uv run jupyter lab analisis_lidar.ipynb
```

### Con R (renv)
```bash
cd /Users/elianah/code/CEIA/CEIA-proyecto_final
R
```
```r
source("demo/Algoritmo A.R - Taller UNJu.R")
```

## Comandos Útiles de uv

```bash
# Ver dependencias instaladas
uv pip list

# Congelar dependencias actuales
uv pip freeze > requirements.txt

# Crear nuevo proyecto
uv init my-project

# Agregar dependencia de desarrollo
uv add --dev pytest

# Ejecutar comando en el entorno
uv run python -c "import numpy; print(numpy.__version__)"

# Limpiar cache
uv cache clean
```

## Recursos

- [uv Documentation](https://docs.astral.sh/uv/)
- [laspy Documentation](https://laspy.readthedocs.io/)
- [lidR R Package](https://r-lidar.github.io/lidRbook/)
- [renv Documentation](https://rstudio.github.io/renv/)

## Notas

- El análisis en R está completamente funcional y genera todos los outputs esperados
- El notebook Python está en desarrollo y puede no tener todas las funcionalidades del script R
- Para análisis LIDAR profesional, lidR (R) sigue siendo la opción más completa
- Python es mejor para integración con otros workflows de ciencia de datos
