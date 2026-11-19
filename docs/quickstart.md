
# Guía rápida

> Tiempo medido en ejecución completa del 10 de septiembre de 2026 con 131 millones de puntos. El pipeline completo demora varias horas con ajuste de hiperparámetros con 50 ensayos. La ejecución incremental sin ajuste es de 30 a 90 minutos. Requisitos: Python 3.11, Git y ocho gigabytes de memoria. Sistema de referencia: EPSG:5346, que corresponde a POSGAR 2007 Argentina faja 4.

Esta página permite poner en marcha el pipeline sin experiencia previa en inteligencia artificial. Cada paso indica el comando exacto y el resultado esperado.

> **¿Es tu primer día con la herramienta y no venís de la parte técnica?** Empezá por el [onboarding](onboarding.md): son 8 etapas, desde qué hace la herramienta hasta cómo correr el pipeline, sin jerga. Esta página assumes que ya sabés lo que estás instalando.

## Antes de empezar

### Requisitos

* Python 3.11 instalado. El gestor `uv` lo verifica de forma automática.
* Git para clonar el repositorio.
* Conexión a internet para descargar dependencias la primera vez.

No es necesario contar con GPU. El pipeline funciona en CPU. La GPU solo acelera la variante PointNet, que es experimental.

### Conceptos mínimos

* **Nube de puntos:** conjunto de puntos tridimensionales capturados por el sensor LiDAR. Cada punto tiene coordenadas y altura.
* **Reproducibilidad:** capacidad de repetir la ejecución y obtener los mismos resultados con los mismos datos y parámetros. Se aplica con `dvc repro`.
* **Wiki en GitHub Pages:** sitio de documentación navegable con búsqueda en español. Se publica de forma automática al hacer push a `main`.

## Instalación

### Clonar el repositorio

```bash
git clone https://github.com/ElianaHarriet/CEIA-lidar-tree-detection.git
cd CEIA-lidar-tree-detection
```

Si faltan los submódulos de tesis y planificación, de forma opcional ejecutar:

```bash
git submodule update --init --recursive  # opcional, solo para tesis y planificación
```

### Instalar el gestor uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
uv --version
```

En caso de que el comando no se encuentre, agregar al `PATH`:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

## Primera ejecución

### Instalar dependencias

```bash
cd forest_lidar_pipeline
uv sync --all-groups
```

Este comando instala alrededor de treinta librerías. La primera vez demora varios minutos. Las librerías principales se explican en la sección siguiente.

### Ejecutar el pipeline completo

```bash
uv run dvc repro
```

Este comando ejecuta las 57 etapas de forma secuencial y genera los resultados en `data/06_reporting/`. Si el pipeline ya se ejecutó y no hubo cambios, el mensaje es `Everything is up to date`.

Para ejecutar solo una parte:

```bash
uv run dvc repro train_baselines        # solo clasificación por grupo
uv run dvc status                       # muestra qué etapas faltan
uv run dvc dag | dot -Tpng > dag.png    # genera el grafo del pipeline
```

### Etapas congeladas (PointNet++)

Dos etapas están marcadas como `frozen: true` en `dvc.yaml`:

| Etapa | Resultado que protege |
|---|---|
| `train_pointnet` | `data/06_reporting/pointnet_results/` |
| `train_pointnet_especie` | `data/06_reporting/pointnet_results_especie/` |

Sus resultados se entrenaron con GPU en el cluster (Mendieta), no en esta máquina. Al estar congeladas, `uv run dvc repro` las **salta**: no las re-ejecuta, así que una corrida local nunca borra los números reales con un marcador de posición.

Para obtenerlos en una máquina nueva:

```bash
uv run dvc pull data/06_reporting/pointnet_results
uv run dvc pull data/06_reporting/pointnet_results_especie
```

Eso solo funciona si el remoto DVC está configurado (ver [Antes de empezar](#antes-de-empezar)). Cada persona usa su propio remoto: quien no lo tenga seteado solo verá las etapas de CPU.

## Librerías y dependencias

El archivo `forest_lidar_pipeline/pyproject.toml` concentra las dependencias. Se organizan en dos grupos.

**Dependencias principales:**

* **Procesamiento LiDAR:** `pdal`, `laspy[lazrs]` y `rasterio` para leer nubes y rasters; `geopandas` y `shapely` para geometrías; `scipy` y `scikit-image` para filtros y segmentación.
* **Modelado tabular:** `scikit-learn`, `xgboost` y `lightgbm` para los modelos de Random Forest y potenciación de gradiente; `optuna` para búsqueda de hiperparámetros; `pyarrow` y `pyyaml` para tablas y configuración.
* **Modelado tridimensional:** `torch`, `torchvision` y `torchaudio` para PointNet++. Esta parte puede omitirse si no hay GPU.
* **Reproducibilidad y datos:** `dvc` y `dvc-task` para versionado de datos; `dagshub` para registro; `hydra-core` para configuración; `wandb` para registro de experimentos.

**Dependencias de desarrollo y documentación:**

* `pytest`, `pytest-cov` y `hypothesis` para pruebas; `matplotlib` y `seaborn` para figuras; `Sphinx con Furo y MyST` para la wiki en GitHub Pages.

La instalación con `uv sync --all-groups` incluye ambos grupos. Para trabajo exclusivamente en CPU, la instalación es idéntica; la diferencia está en el parámetro `train.gpu_available`.

### `train.gpu_available`

Es un interruptor en `params.yaml` que le dice al script de PointNet si hay placa gráfica. En una máquina sin GPU el valor correcto es `false` y **no debe cambiarse**:

* Si los resultados reales del cluster ya están en `data/06_reporting/pointnet_results/`, el script los **conserva** y escribe un marcador de posición en su lugar.
* Si se quitara el parámetro o se pusiera `true` sin GPU, el script intentaría entrenar en la CPU y **reemplazaría los números reales** por una corrida incompleta.

En resumen: `gpu_available: false` es la protección que hace compatible una corrida local con los resultados de Mendieta. Quien corra PointNet++ con GPU real lo pone en `true` únicamente dentro del cluster (ver `unc/`).

## Ver resultados

Al finalizar, los archivos se encuentran en `forest_lidar_pipeline/data/06_reporting/`:

```
consolidated_report/consolidated_report.json  # resumen con métricas
consolidated_report/figures/confusion_*_norm.png  # matrices de confusión por fold
error_analysis/errors.gpkg  # 12 casos de prueba con tipo de error
error_analysis/error_map.png  # mapa de errores en el predio
shap_grupo/shap_beeswarm.png  # importancia de variables
species_predictions.gpkg  # 2442 árboles para abrir en QGIS
predicted_las/  # 2443 archivos (2442 LAZ, uno por árbol, más species_mapping.json)
```

Para abrir `species_predictions.gpkg` en QGIS: capa, añadir capa vectorial, seleccionar el archivo, elegir el sistema EPSG:5346 y simbolizar por `predicted_species` con las categorías dominante y codominante.

## Consultar la wiki

La wiki se publica en GitHub Pages al hacer push a `main` en el repositorio donde esté alojada. La dirección es `https://<usuario-o-organizacion>.github.io/<repositorio>/`. En este repositorio es `https://elianaharriet.github.io/CEIA-lidar-tree-detection/` y, luego del fork para el equipo, será `https://<usuario-inta>.github.io/CEIA-lidar-tree-detection/` con la misma configuración. No requiere comando local para el uso no técnico.

Para vista previa local con Sphinx:

```bash
uv run --with sphinx --with myst-parser --with sphinx-design --with furo sphinx-build -b html docs docs/_build/html
python3 -m http.server 8000 --directory docs/_build/html
# Wiki en http://localhost:8000
```

Como alternativa simple, el script busca un puerto libre y levanta la vista previa de forma local:

```bash
./serve_docs.sh
# Wiki en http://localhost:8000  o 8001 si 8000 está ocupado
```

## Qué esperar de la primera ejecución

* La terminal muestra el avance etapa por etapa. Cada etapa indica el tiempo transcurrido.
* Los reportes se generan de forma incremental en `data/06_reporting/`. No es necesario esperar al final para ver los primeros resultados.
* Si la ejecución se interrumpe, al relanzar `uv run dvc repro` continúa desde la última etapa completada.

## Solución de problemas frecuentes

| Mensaje | Causa | Acción |
|---|---|---|
| `uv: command not found` | `uv` no está en el `PATH` | Ejecutar `export PATH="$HOME/.local/bin:$PATH"` |
| `tune: always_changed` | La etapa de ajuste siempre se reevalúa | Comportamiento esperado, no es un error |
| `CUDA not available` | No hay GPU en la máquina | Dejar `train.gpu_available: false` en `params.yaml`; no entrenar PointNet++ en local |
| `tiling_report.json deleted` | Archivo intermedio no encontrado | Ejecutar `uv run dvc checkout tiling` |
| `port already in use` | Puerto 8000 ocupado | Usar `./serve_docs.sh` que busca un puerto libre |

## Nota sobre carpetas legadas

Las carpetas `data/` en la raíz y `lab/` contienen exploración previa al pipeline actual. Se conservan por historial. La ruta canónica para reproducir resultados es `forest_lidar_pipeline/data/`. Ver la página de [inicio](index.md) para el mapa de rutas.
