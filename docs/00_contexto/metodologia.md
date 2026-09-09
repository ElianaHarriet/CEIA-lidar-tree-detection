# Bloque 00: contexto e inicio del proyecto

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la etapa inicial del trabajo con INTA Yuto, que enmarca todo el desarrollo técnico posterior. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. La evaluación se realiza con validación espacial dentro del sitio, con particiones por bloques y validación cruzada espacial, y con métricas como *macro-F1*, que corresponde al promedio no ponderado de la medida *F1* por clase.

## Objetivos de este bloque

* acordar el alcance, los objetivos y los criterios de éxito con INTA Yuto y la dirección del trabajo;
* relevar a las partes interesadas y el plan de entrega de datos de campo;
* explorar herramientas de procesamiento de nubes de puntos y definir el stack técnico;
* dejar configurada la estructura de carpetas y el pipeline reproducible que usan los bloques siguientes.

## Sprint 0: planificación del proyecto

### 1. Redacción del plan de proyecto

Período: enero a diciembre de 2025.
Estado: completo.

El plan de proyecto es el documento fundacional del trabajo final. Describe el alcance, los objetivos, las partes interesadas, el cronograma tentativo y los criterios de éxito. Este documento se elaboró con base en la articulación entre el Laboratorio de Sistemas Embebidos de FIUBA y la Estación Experimental INTA Yuto, y se ajustó durante el bimestre con reuniones de seguimiento.

Proceso seguido:

| Hito | Estado |
|---|---|
| borrador inicial redactado | completo |
| revisión interna | completo |
| revisión con INTA Yuto | completo |
| aprobación formal del plan | completo |
| versión final subida al repositorio | completo |

Entregable: repositorio [ElianaHarriet/CEIA-gestion_de_proyectos](https://github.com/ElianaHarriet/CEIA-gestion_de_proyectos) y archivo [`plan_proyecto/charter.pdf`](https://github.com/ElianaHarriet/CEIA-gestion_de_proyectos/blob/main/plan_proyecto/charter.pdf).

### 2. Conversaciones iniciales con INTA Yuto y la dirección

Período: septiembre a octubre de 2025, con seguimiento durante el bimestre y consolidación en diciembre de 2025.
Estado: completo.

Las primeras conversaciones con INTA Yuto, a través del Ing. Martín Galarza, y con la dirección del trabajo comenzaron en septiembre y octubre de 2025. El intercambio continuó durante todo el bimestre y cerró con una reunión de consolidación en diciembre de 2025 para confirmar el plan definitivo.

Resultados principales:

* INTA Yuto revisó y aprobó el plan de proyecto;
* se acordó el dominio del problema: detección y clasificación de árboles individuales en datos *LiDAR* de bosque nativo de Yungas, Jujuy;
* se definió la fuente de datos principal: vuelos *LiDAR* con datos de campo asociados, con archivos de copas y árboles medidos en campo;
* se estableció un cronograma de entrega de datos en etapas, con alrededor de 48 árboles en la primera entrega y cerca de 300 en cada una de las dos entregas siguientes.

Pasos acordados para la etapa siguiente: la incorporación del conjunto de datos real se reservó para el sprint siguiente, una vez clarificado el alcance. En esa instancia también se acordó que los datos de campo incluirían especie con su código, diámetro a la altura del pecho y altura de fuste.

## Sprint 1: familiarización y configuración técnica

### 3. Familiarización con herramientas

Período: sprint 1.
Estado: completo.

El objetivo de este bloque fue configurar el entorno de trabajo y evaluar herramientas de procesamiento de nubes de puntos antes de definir el stack del pipeline. El trabajo se organizó en dos exploraciones paralelas, una en R y otra en Python, y se compartió con INTA Yuto para validar el entorno inicial.

#### 3.1 Exploración en R con lidR

Se realizó una demostración en R con el paquete `lidR` sobre datos del taller de la UNJu, con los archivos `Taller UNJu.las` y `Pasto.las`.

Herramientas evaluadas:

* `lidR` en R: lectura, visualización y primeras métricas de nubes de puntos, con algoritmos de segmentación individual de copas como Li2012 y Dalponte2016;
* `renv`: gestión de entorno reproducible en R.

La exploración mostró que `lidR` ofrece algoritmos de segmentación de copas maduros y bien documentados, pero su integración con modelos de IA como *PyTorch* y *scikit-learn* resulta más limitada que en Python.

#### 3.2 Exploración en Python con laspy y PDAL

En paralelo se evaluaron herramientas equivalentes en Python:

| Herramienta | Función |
|---|---|
| `laspy` | lectura y escritura de archivos `.las` y `.laz` en Python |
| `PDAL` | pipeline declarativo en formato JSON para filtros, reproyección, teselado y eliminación de ruido |
| `pdal` con enlace en Python | ejecución de pipelines PDAL desde Python |
| `shapely` | operaciones espaciales vectoriales, como punto en polígono e índice STRtree |
| `pyproj` | reproyección de coordenadas y manejo de sistema de referencia |

#### 3.3 Decisión del stack

Se optó por Python con PDAL y `laspy` como stack principal por tres motivos:

1. integración con aprendizaje automático: el ecosistema Python con *PyTorch*, *scikit-learn* y *numpy* es el estándar para entrenar modelos de clasificación sobre nubes de puntos;
2. reproducibilidad con DVC: las herramientas de flujo reproducible y su integración con DagsHub cuentan con soporte nativo en Python;
3. mantenibilidad: un único lenguaje reduce la carga cognitiva y simplifica la integración continua.

El código de exploración en R se conserva en `lab/` como referencia.

### 4. Investigación de pipelines con inteligencia artificial

Período: sprint 1.
Estado: completo.
Prioridad: alta.

Se revisó bibliografía y recursos técnicos sobre pipelines de IA aplicados a datos forestales y *LiDAR* con el fin de identificar enfoques probados antes de diseñar la arquitectura del modelo.

#### 4.1 Recursos revisados

* Forest Data Processing with AI, revisión de pipelines para datos forestales que incluye segmentación de copas, clasificación de especies y estimación de biomasa con aprendizaje profundo sobre nubes de puntos, adjunto en el ticket [86ae98udk](https://app.clickup.com/t/86ae98udk);
* IA Resources: Student Annual Project, guía de recursos de IA para proyectos académicos anuales con referencias a arquitecturas de nube de puntos como *PointNet*, *PointNet++* y *DGCNN* y a bancos de prueba en conjuntos forestales, adjunto en el mismo ticket.

#### 4.2 Enfoques identificados

| Enfoque | Descripción | Relevancia para este proyecto |
|---|---|---|
| clasificación punto a punto | cada punto recibe una clase como suelo, vegetación baja o copa | útil para preprocesamiento y eliminación de ruido, con menor aporte para clasificación de especie |
| segmentación de instancias | detección de árboles individuales mediante DBSCAN o algoritmos basados en modelo de altura de copas | paso previo necesario antes del clasificador de especie |
| aprendizaje profundo sobre nubes de puntos con *PointNet++* | clasificación de nubes de puntos por árbol individual | enfoque central del proyecto |
| ingeniería de características clásica con aprendizaje automático | extracción de métricas *LiDAR* como percentiles de altura, densidad y retornos, con Random Forest o *XGBoost* | línea de base sólida con menor exigencia de datos etiquetados |

#### 4.3 Decisiones técnicas derivadas

1. arquitectura objetivo: *PointNet++* o variante para clasificación de especie por árbol individual, adecuada para conjuntos pequeños y puntos con distribución irregular;
2. línea de base imprescindible: Random Forest sobre características estadísticas *LiDAR* como percentiles de altura, intensidad y densidad, que no requiere placa gráfica y resulta interpretable;
3. pipeline en dos fases: fase uno para ingesta y características, ejecutable en CPU, y fase dos para entrenamiento, configurable para GPU con experimentos registrados en DagsHub.

### 5. Configuración de la estructura de carpetas y pipeline

Período: sprint 1, posterior al análisis exploratorio.
Estado: completo.

Este bloque implementó la arquitectura MLOps del proyecto, que sostiene la reproducibilidad de punta a punta.

#### 5.1 Repositorio y gestión de dependencias

* repositorio: `CEIA-lidar-tree-detection`, que corresponde a este repositorio;
* gestión de dependencias: `uv` con `pyproject.toml`;
* versionado de datos: DVC con almacenamiento en DagsHub.

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. El grupo principal incluye `pdal` y `laspy` para *LiDAR*, `geopandas` y `shapely` para geometrías, `scikit-learn`, `xgboost` y `lightgbm` para modelado tabular y `torch` para la variante tridimensional. El grupo de desarrollo y documentación incluye `pytest`, `matplotlib` y `sphinx` con `myst-parser` para esta wiki. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

#### 5.2 Estructura de datos

```
forest_lidar_pipeline/data/
├── 01_raw/          # archivos .las crudos, inmutables
├── 01_raw_tiles/    # teselas .laz de 100 por 100 metros con solape de 15 metros
├── 02_external/     # archivos vectoriales de INTA Yuto, como Copa.shp y Arboles.shp
├── 03_interim/      # teselas sin ruido en cleaned_tiles/
├── 04_features/     # tensores para aprendizaje profundo, previsto para etapas posteriores
├── 05_models/       # puntos de control y artefactos de entrenamiento, previsto para etapas posteriores
└── 06_reporting/    # reportes en formato JSON del pipeline
```

El diseño sigue el principio de inmutabilidad de los datos crudos: cada etapa escribe en su propio directorio de salida y nunca modifica la entrada.

#### 5.3 Pipeline con DVC

El archivo `dvc.yaml` define las etapas en orden:

```
tiling: teselado
eda: análisis exploratorio
denoise: eliminación de ruido
ingest_labels: ingesta de etiquetas
consistency_check: control de consistencia
```

Los parámetros configurables se concentran en `params.yaml`, que incluye sistema de referencia, tamaño de tesela, solape, filtros de ruido y umbrales de consistencia.

#### 5.4 Integración con DagsHub

El remoto de DVC apunta a DagsHub para:

* versionado de datos binarios como teselas y reportes;
* seguimiento de experimentos con compatibilidad *MLflow*;
* visibilidad del pipeline para la dirección y para INTA Yuto.

Para detalles de configuración, ver [forest_lidar_pipeline/DVC_GUIDE.md](../../forest_lidar_pipeline/DVC_GUIDE.md).

## Tickets de referencia

| Sprint | Ticket | Nombre | Estado |
|---|---|---|---|
| sprint 0 | [86adb56tx](https://app.clickup.com/t/86adb56tx) | redacción del plan de proyecto | cerrado |
| sprint 0 | [86adb56uj](https://app.clickup.com/t/86adb56uj) | conversaciones iniciales con INTA Yuto y la dirección | cerrado |
| sprint 1 | [86adb56vt](https://app.clickup.com/t/86adb56vt) | familiarización con herramientas como PDAL, laspy y lidR | cerrado |
| sprint 1 | [86ae98udk](https://app.clickup.com/t/86ae98udk) | investigación de pipelines con inteligencia artificial | cerrado |
| sprint 1 | [86adb56w6](https://app.clickup.com/t/86adb56w6) | configuración de estructura de carpetas y archivo de configuración, HU1 | cerrado |

## Navegación cruzada

* decisiones de arquitectura y compromisos de diseño: [design_decisions.md](design_decisions.md)
* evolución por sprints y métricas: [development_timeline.md](development_timeline.md)
* relato del avance: [../informes/2026-05-22-informe-avance-01.md](../informes/2026-05-22-informe-avance-01.md)

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
