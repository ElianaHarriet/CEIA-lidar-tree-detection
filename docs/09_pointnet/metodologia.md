# Bloque 09: clasificación de especies y grupos con PointNet++

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la clasificación de árboles a partir de nubes de puntos tridimensionales con *PointNet++* y validación cruzada espacial. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. La evaluación se realiza con validación espacial dentro del sitio y con métricas como *macro-F1*, que corresponde al promedio no ponderado de la medida *F1* por clase, y con explicabilidad mediante *SHAP*, que corresponde a *SHapley Additive exPlanations*.

Para facilitar la lectura no técnica: *PointNet++* es una red neuronal que aprende directamente sobre nubes de puntos sin rasterizar; la validación cruzada espacial divide el predio en franjas geográficas para probar generalización a zonas no vistas; y el nivel taxonómico permite elegir entre grupo ecológico, familia o especie según la cantidad de muestras disponibles.

![Matriz de confusión normalizada por grupo ecológico](../assets/confusion_grupo.png)
*Matriz de confusión normalizada para los dos grupos ecológicos. Las filas corresponden al grupo real y las columnas al grupo predicho. Los valores se expresan en proporción por fila.*

## Objetivos y criterios de aceptación

### Objetivos

* entrenar clasificación directa sobre nubes por árbol con *PointNet++* con validación cruzada espacial en tres franjas contiguas en Y;
* comparar contra líneas de base tabulares y reportar desempeño por grupo ecológico con matriz de confusión y por especie como borrador;
* dejar trazabilidad completa de taxonomía, particiones y métricas con reproducibilidad entre CPU y GPU.

### Criterios de aceptación

* HU7 opera sobre grupos ecológicos con dos clases y 38 muestras con 23 y 15 por grupo;
* HU8 por especie con cinco clases se mantiene como borrador aspiracional con 22, nueve, cinco, uno y uno por clase;
* la comparación usa *macro-F1* como métrica primaria y validación espacial sin fuga entre franjas.

## Definición taxonómica

El archivo `config/taxonomy.yaml`, compartido con el bloque 08, mapea cada código de especie a su familia y a su grupo ecológico.

* `species_to_family` con cinco mapeos en Apocynaceae, Fabaceae, Anacardiaceae, Bignoniaceae y Rubiaceae, con correspondencia uno a uno con especie y sin ganancia de balance;
* `species_to_group` con HAIM y SCLO en dominante con 23 casos y ASQU, ANCO y CAPA en subdominante con 15 casos, usado como objetivo de HU7;
* el parámetro `train.taxonomy.level` en `params.yaml` controla el valor por defecto y la opción `--taxonomy-level` en la línea de comandos lo sobreescribe para HU8.

Por qué grupos y no familia: familia replica especie en este conjunto y no mejora balance, mientras que el agrupamiento ecológico reduce a dos clases más balanceadas y mantiene relevancia para el manejo forestal de INTA Yuto.

## Arquitectura del módulo

El código se encuentra en `steps/09_pointnet/`:

| Archivo | Responsabilidad |
|---|---|
| `dataset.py` | `TreePointCloudDataset` para carga de LAZ por árbol, muestreo, normalización, niveles `grupo`, `familia` o `especie` y partición espacial |
| `model.py` | `PointNetPlusPlus` con normalización por capas, dropout configurable y canales de entrada variables con tres sin RGB y seis con RGB |
| `utils.py` | `compute_metrics` con *macro-F1*, exactitud, exactitud balanceada, *F1* por clase y matriz de confusión, y `EarlyStopping` |
| `train.py` | interfaz de línea de comandos y bucle de entrenamiento con validación cruzada espacial, Adam, frenado temprano y persistencia de puntos de control y métricas |
| `tune_pointnet.py` | búsqueda de hiperparámetros con Optuna sobre tasa de aprendizaje, dropout, lote, cantidad de puntos, canales y uso de RGB |
| `predict.py` | inferencia sobre árboles etiquetados en `tree_clouds_labeled/` con el modelo entrenado |
| `load_tree_clouds.py` | extracción de nubes por árbol desde teselas segmentadas |

## Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. Para este bloque se usan `torch` en versión 2.9 o superior para la red *PointNet++*, `laspy` con `lazrs` para lectura de LAZ por árbol, `scikit-learn` para exactitud balanceada y matriz de confusión, `optuna` para búsqueda de hiperparámetros, `pyyaml` para taxonomía y `numpy` para normalización de nubes. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

## Conjunto de datos

### TreePointCloudDataset

* lee archivos LAZ individuales por árbol en `tree_clouds_labeled/{treeID}.laz`;
* cada árbol se muestrea a `n_points` fijos con valor por defecto en 2048 con o sin reemplazo y con sobremuestreo con reemplazo si tiene menos puntos;
* normalización con centrado en media cero y escalado a norma unitaria por nube;
* si `use_rgb` es verdadero, las tres coordenadas RGB normalizadas entre cero y uno se concatenan y dan seis canales;
* `taxonomy_level` con valores `grupo`, `familia` o `especie` y valor por defecto `grupo` vía `params.yaml` en `train.taxonomy.level` elige la columna objetivo en `fold_assignments.csv` con `Grupo`, `Familia` o `Especie` y define `species_mapping` con dos clases de grupo o cinco de especie;
* `get_fold(fold_id)` devuelve subconjuntos de entrenamiento y validación según `fold_assignments.csv`.

```python
# HU7 con grupo y valor por defecto
ds = TreePointCloudDataset(..., fold_path=".../fold_assignments.csv", taxonomy_level="grupo")  # dos clases: Dominante y Subdominante con 23 y 15

# HU8 borrador con especie
ds = TreePointCloudDataset(..., taxonomy_level="especie")  # cinco clases: SCLO, CAPA, ASQU, HAIM y ANCO
```

### Partición espacial con tres franjas contiguas en Y

Tres franjas por banda contigua en Y según `steps/08_model/spatial_split.py` con asignación en `assign_fold`. Este diseño evita fuga espacial y deja franjas con distribuciones desbalanceadas por geografía, con franja cero con diez dominantes y dos subdominantes, franja uno con cuatro y siete y franja dos con siete y cuatro para grupos.

## Modelo con PointNet++

### Arquitectura

```
Entrada con (B, N, C) con B lote, N puntos y C canales con tres o seis
  |
Abstracción de conjunto con perceptrón multicapa 3 a 32 a 32 a 64
  |
Abstracción de conjunto con perceptrón multicapa 64 a 64 a 64 a 128
  |
Abstracción de conjunto con perceptrón multicapa 128 a 128 a 256 a 512
  |
Rasgos globales por agrupamiento de máximo
  |
Clasificador lineal 512 a cantidad de clases con dos para grupo y cinco para especie
  |
Salida con (B, cantidad de clases) con logits
```

Los canales ocultos son configurables vía `hidden_channels` con valor por defecto `32 64 128 256` según `params.yaml` con `train.hidden_channels`. Este valor se propaga a `steps/09_pointnet/model.py` y define las cuatro etapas del *PointNet++*.

### Hiperparámetros

| Parámetro | Valor por defecto | Configurable en |
|---|---|---|
| `n_points` | 2048 | `params.yaml` |
| `hidden_channels` | `32 64 128 256` | `params.yaml` |
| `dropout` | 0,7 | `params.yaml` |
| `learning_rate` | 0,001 | `params.yaml` |
| `weight_decay` | 0,001 | `params.yaml` |
| `batch_size` | 32 | `params.yaml` |
| `epochs` | 100 | `params.yaml` |
| `patience` | diez | `params.yaml` |
| `use_rgb` | verdadero | `params.yaml` |
| `taxonomy_level` | grupo | `params.yaml` y línea de comandos |

### Regularización y estrategia de tasa de aprendizaje

* normalización por capas después de cada capa del perceptrón multicapa;
* decaimiento de pesos con L2 (*weight_decay* configurable, por defecto 0,001);
* frenado temprano con paciencia configurable sobre *macro-F1* (por defecto diez épocas);
* dropout en el clasificador (configurable, por defecto 0,7).

#### Estrategia de tasa de aprendizaje

Se utiliza **tasa de aprendizaje fija** (*learning rate* fijo en 0,001 por defecto, configurable en `params.yaml` bajo `train.learning_rate`) **sin programador de tasa de aprendizaje** (*learning rate scheduler*). La decisión técnica se fundamenta en:

1. **Tamaño de muestra por franja**: con validación cruzada espacial en tres franjas, cada franja de entrenamiento contiene aproximadamente 25 árboles (25-23 muestras). Un programador de tasa de aprendizaje típico (p. ej., *ReduceLROnPlateau*, *CosineAnnealing*, *OneCycleLR*) requiere múltiples épocas sin mejora para activarse o ciclos completos de oscilación; con ~25 muestras por franja y validación cada época, el número de épocas efectivas antes del frenado temprano (paciencia de diez) es insuficiente para que un programador actúe de manera significativa.

2. **Frenado temprano como regularización principal**: el criterio de parada temprana con paciencia de diez épocas sobre *macro-F1* de validación actúa como mecanismo de regularización principal. Al detener el entrenamiento cuando la métrica deja de mejorar, se evita el sobreajuste sin necesidad de reducir la tasa de aprendizaje.

3. **Estabilidad con tasa fija**: la tasa de aprendizaje fija de 0,001 (configurable en `params.yaml` bajo `train.learning_rate`) combinada con decaimiento de pesos L2 (*weight_decay* = 0,001) y *dropout* 0,7 en el clasificador proporciona estabilidad suficiente para la convergencia en el número de épocas efectivas (típicamente 20-40 antes del frenado temprano).

3. **Simplicidad y reproducibilidad**: una tasa fija elimina hiperparámetros adicionales del programador (factor de reducción, paciencia del programador, umbral, longitud de ciclo, etc.), simplifica la reproducción y reduce el espacio de búsqueda en la optimización de hiperparámetros con Optuna.

> **Nota de redacción**: esta justificación se incluye como decisión de redacción técnica, no como historia del proyecto. La ausencia de *scheduler* es una decisión de diseño deliberada dados los tamaños de muestra por franja (~25 árboles/ franja) y el uso de frenado temprano como mecanismo principal de regularización. No se evaluaron programadores alternativos durante el proyecto; la decisión se documenta aquí por transparencia metodológica.

## Entrenamiento con validación cruzada espacial

### Validación cruzada con k en tres

```
Para cada franja f en [0, 1, 2]:
    máscara de entrenamiento con fold_id distinto de f con cerca de dos tercios de los datos y 22 a 23 de 38
    máscara de validación con fold_id igual a f con cerca de un tercio y 11 a 12 de 38

    Por época:
        1. train_epoch con pasada hacia adelante, retropropagación y paso de optimizador
        2. validate con evaluación en el conjunto de validación
        3. early_stopping.step con F1 de validación

    Guardar el mejor modelo por macro-F1 de validación
```

La métrica de frenado temprano es *macro-F1* en el conjunto de validación, binaria para grupo con Dominante y Subdominante y de cinco clases para especie.

### Métricas por franja y agregadas

Por cada franja se reportan *macro-F1*, exactitud, exactitud balanceada, pérdida con entropía cruzada, matriz de confusión y *F1* por clase.

Métricas agregadas con `mean_macro_f1` y `std_macro_f1`, exactitud balanceada y puntos de control por franja con `fold_{id}_best.pt`.

## Resultados

Con 38 árboles etiquetados tras el barrido con 7,0 metros, el rendimiento queda acotado por cantidad de muestras pero mejora la señal del agrupamiento a dos clases frente a cinco especies.

### Líneas de base tabulares de referencia con validación espacial en tres franjas contiguas en Y

Las líneas de base usan `Grupo` con 23 y 15 y `max_distance` en 7,0 según `consolidated_report.json` de septiembre de 2026:

| Modelo | *macro-F1* | micro-*F1* | exactitud balanceada | clases | Nota |
|---|---|---|---|---|---|
| *Random Forest* tuneado con 275, 16 y 6 | 0,705 con desvío 0,109 | 0,711 | 0,774 | dos | mejor HU7 en `consolidated_report` |
| *Random Forest* sin ajuste | 0,64 con desvío 0,16 | 0,71 | 0,74 | dos | 111 características sin sesgo, referencia |
| *XGBoost* | 0,576 con desvío 0,188 | 0,605 | 0,667 | dos |  |
| *LightGBM* | 0,386 con desvío 0,026 | 0,632 | 0,50 | dos |  |

A nivel de especie con cinco clases y 22, nueve, cinco, uno y uno, HU8 borrador: *Random Forest* tuneado con 425, 14 y 8 con 0,544 y micro 0,737, *XGBoost* con 0,452 y *LightGBM* con 0,086. Familia mantiene correspondencia uno a uno con especie. Prueba externa por grupo con 0,580 y matriz `[[3, 5], [0, 4]]` con entrenamiento en 0,972 ya reportada en `consolidated_report`.

### *PointNet++* y estado actual

| Estado | Detalle |
|---|---|
| código | implementado con `taxonomy_level` y pruebas que superan |
| entrenamiento en GPU | clúster Mendieta operativo y reentrenamiento con `taxonomy_level` en grupo con dos clases mejora convergencia frente a cinco; métrica real con 0,567 y desvío 0,044 según `consolidated_report.json` |
| ejecución local | `train.gpu_available` en falso genera salida transitoria con `placeholder` en `data/06_reporting/pointnet_results/metrics.json` para permitir `dvc repro` en CPU; el despliegue real en GPU se realiza con `unc/deploy_pointnet.sh` |
| conjunto local | `TreePointCloudDataset` verifica 38 LAZ con dos clases para grupo con 23 y 15 y cinco para especie con 22, nueve, cinco, uno y uno, con `n_points` en 2.048 y `hidden_channels` en `32 64 128 256` |

Los puntos de control previos del 25 de julio de 2026 con cinco clases son incompatibles con el modelo de dos clases y requieren reentrenamiento con `unc/deploy_pointnet.sh` que propaga `train.taxonomy.level`.

Los resultados agregados quedan en `data/06_reporting/model_results/comparison.json` tras `dvc repro`.

### Ajuste de hiperparámetros con Optuna

El módulo `steps/09_pointnet/tune_pointnet.py` reutiliza `train_with_spatial_cv` (no está cableado en `dvc.yaml`; el ajuste versionado es `tune_baselines*` para el tabular):

| Parámetro | Espacio de búsqueda |
|---|---|
| `learning_rate` | log uniforme entre 1e-4 y 1e-2 |
| `weight_decay` | log uniforme entre 1e-6 y 1e-2 |
| `dropout` | entre 0,2 y 0,8 |
| `batch_size` | cuatro, ocho, 16 |
| `n_points` | 1024, 2048, 4096 |
| `hidden_channels` | `32 64 128 256`, `64 128 256 512`, `32 64 128` |
| `use_rgb` | verdadero, falso |

Cada ensayo entrena tres franjas en GPU. Para HU8 borrador se añade `--taxonomy-level especie` al comando de Optuna.

### Flujo de despliegue en GPU con Mendieta

| Script | Rol |
|---|---|
| `unc/deploy_pointnet.sh --watch` | sincroniza código y datos con `config/taxonomy.yaml`, envía `train_pointnet.slurm`, espera y descarga resultados |
| `unc/integrate_pointnet.sh <dir>` | copia a `pointnet_results/`, ejecuta `dvc commit train_pointnet` y luego `dvc repro organize_results export_predictions` |
| `unc/retry_fetch_and_integrate.sh` | reintento resiliente |

Flujo típico:

```bash
# 1. Líneas de base HU7 con grupo
cd forest_lidar_pipeline
uv run python steps/08_model/train_baselines.py --taxonomy-level grupo --output-dir data/06_reporting/baseline_results_grupo ...

# 2. PointNet HU7 con grupo y salida transitoria local
uv run python steps/09_pointnet/train.py --taxonomy-level grupo --gpu-available false ...

# 3. HU8 borrador con especie para INTA Yuto sin afectar HU7
uv run python steps/08_model/train_baselines.py --taxonomy-level especie --output-dir data/06_reporting/baseline_results_especie ...
uv run python steps/09_pointnet/train.py --taxonomy-level especie --output-dir data/06_reporting/pointnet_results_especie ...

# 4. Despliegue en Mendieta con entrenamiento real
cd unc
./deploy_pointnet.sh --watch  # lee train.taxonomy.level con grupo por defecto
```

## Reproducibilidad

Para reproducir líneas de base y *PointNet++* con salida transitoria local se usa:

```bash
uv run dvc repro train_baselines train_pointnet --force
uv run pytest tests/test_pointnet/ -q
uv run dvc status
```

Criterio de consistencia: el pipeline queda en estado `Data and pipelines are up to date`, los reportes en formato JSON quedan disponibles con `metrics.json` por franja y el modo con `gpu_available` en falso no bloquea `organize_results` ni `export_predictions`.

## Referencias cruzadas

* metodología de ablación y líneas de base tabulares: [../08_model/metodologia.md](../08_model/metodologia.md)
* infraestructura UNC con Mendieta: [infra_unc.md](infra_unc.md)
* esquemas de reportes en formato JSON: [../reporting/outputs_reference.md](../reporting/outputs_reference.md)

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
