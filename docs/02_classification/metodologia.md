# Bloque 02: clasificación de suelo y vegetación

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la separación entre suelo y vegetación que prepara la nube para la normalización de alturas, la rasterización y la segmentación posterior. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. Este bloque usa la clasificación provista por el proveedor y la deja en un formato auditable para las etapas siguientes.

## Objetivos de este bloque

* reutilizar la clasificación de origen provista por INTA Yuto sin introducir reclasificación adicional en esta etapa;
* excluir el ruido de tipo 7 y dejar suelo y vegetación en un contrato explícito por tesela;
* generar un reporte consolidado reproducible que sirva como centinela para las etapas que siguen.

## Contexto y decisión metodológica

Tras el bloque de ingesta, las teselas limpias en `data/03_interim/cleaned_tiles/` ya contienen clasificación de origen y puntos de ruido detectados en el preprocesamiento.

Para este bloque se decidió:

* reutilizar la clasificación del proveedor, INTA Yuto;
* remover la clase siete, que corresponde a ruido;
* no introducir reclasificación avanzada en este ticket.

Esta decisión mantiene el alcance acotado y deja un contrato claro para las etapas siguientes de modelo digital de terreno, modelo digital de superficie, normalización y controles de desplazamiento vertical.

## Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. Para este bloque se usan `laspy` con `lazrs` para lectura y escritura de archivos `.laz`, `numpy` para conteos vectorizados por clase, `pyyaml` para parámetros y `pytest` para pruebas en `tests/test_classification/`. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

## Esquema de clases en este conjunto de datos

* clase dos: suelo, que corresponde a `ground`;
* clase cero: no clasificado o no suelo, que corresponde a `non-ground` y que en este contexto se usa como vegetación;
* clase siete: ruido, que corresponde a `low-point noise` y que se excluye de la salida.

Definición operativa del reporte: `n_non_ground` representa puntos de entrada que no son suelo ni ruido.

## Flujo de la etapa con DVC

Etapa de DVC: `classify_ground_veg`.

Entradas como centinelas:

* `data/06_reporting/denoise_report.json`;
* `data/06_reporting/consistency_report.json`.

Salida:

* `data/06_reporting/classification_report.json` como centinela para etapas que siguen.

Las teselas de salida en `data/04_features/classified_tiles/` son efímeras: no se versionan con DVC y se eliminan de forma automática una vez que terminan `normalize_heights`, `generate_dtm` y `generate_dsm`, a través de la etapa `cleanup_classified`. Las teselas de entrada en `data/03_interim/cleaned_tiles/` las elimina la propia etapa `classify_ground_veg` al finalizar, también controlada por `pipeline.cleanup_intermediate`.

### Validaciones por tesela

1. clases esperadas con `expected_classes` en cero, dos y siete;
2. fracción mínima de suelo con `min_ground_fraction` en 0,05;
3. tesela vacía con marca `empty_tile`.

Estados posibles por tesela y a nivel global:

* `OK`;
* `WARNING`;
* `ERROR`.

### Reproducibilidad

Para ejecutar la etapa y verificar el estado se usa:

```bash
uv run dvc repro classify_ground_veg
uv run pytest tests/test_classification/ -q
uv run dvc status
```

Criterio de consistencia: el pipeline queda en estado `Data and pipelines are up to date` y el reporte en formato JSON resulta coherente con los parámetros.

## Resultado observado en la corrida de referencia

Reporte global:

* 54 teselas procesadas;
* 51 con estado `OK`;
* tres con estado `WARNING`;
* cero con estado `ERROR`.

La advertencia global proviene de teselas de borde con fracción baja de suelo y no implica fallo de la etapa ni clases inesperadas.

## Alcance y límites

Incluido en este bloque:

* validación de clases esperadas;
* exclusión de ruido de clase siete;
* reporte consolidado reproducible.

Fuera de alcance y previsto para etapas futuras:

* reclasificación avanzada completa;
* modelado geométrico de copa;
* entrenamiento y evaluación de modelos.

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---|---|---|
| clasificación | reclasificar con CSF o SMRF | la clasificación del proveedor resultó suficiente para este bloque |
| clase siete con ruido | mantener en la salida | introduce ruido para rasterización y segmentación |
| política de advertencias | escalar toda advertencia a error | reduce robustez operativa en teselas de borde |

## Lecciones aprendidas

1. Reutilizar una clasificación confiable acelera la entrega sin degradar trazabilidad.
2. Separar `WARNING` de `ERROR` evita cortes innecesarios del pipeline.
3. El reporte por tesela permite identificar patrones de borde y ajustar umbrales con evidencia.

## Referencias de código

| Módulo | Ruta |
|---|---|
| clasificación suelo y vegetación | [steps/02_classification/classify_ground_veg.py](../../forest_lidar_pipeline/steps/02_classification/classify_ground_veg.py) |
| pipeline con DVC | [forest_lidar_pipeline/dvc.yaml](../../forest_lidar_pipeline/dvc.yaml) |
| parámetros | [forest_lidar_pipeline/params.yaml](../../forest_lidar_pipeline/params.yaml) |
| pruebas | [tests/test_classification/](../../forest_lidar_pipeline/tests/test_classification/) |

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
