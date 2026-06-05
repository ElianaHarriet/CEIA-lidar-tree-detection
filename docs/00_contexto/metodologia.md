# Bloque 00 — Contexto e inicio del proyecto

## Objetivo

Documentar las actividades de planificación, relevamiento de stakeholders y exploración inicial de herramientas que dan marco a todo el desarrollo técnico posterior.

---

## Sprint 0 — Planificación del proyecto

### 1. Redacción del plan de proyecto (charter)

**Período:** enero – diciembre 2025  
**Estado:** ✅ Completado

El charter es el documento fundacional del trabajo final. Describe el alcance, objetivos, partes interesadas, cronograma tentativo y criterios de éxito del proyecto.

**Proceso:**

| Hito | Estado |
|---|---|
| Borrador inicial redactado | ✅ |
| Revisión interna | ✅ |
| Revisión con INTA | ✅ |
| Aprobación formal del charter | ✅ |
| Versión final subida al repositorio | ✅ |

**Entregable:**  
Repositorio: [ElianaHarriet/CEIA-gestion_de_proyectos](https://github.com/ElianaHarriet/CEIA-gestion_de_proyectos)  
Archivo: [`plan_proyecto/charter.pdf`](https://github.com/ElianaHarriet/CEIA-gestion_de_proyectos/blob/main/plan_proyecto/charter.pdf)

---

### 2. Conversaciones iniciales con INTA y director

**Período:** septiembre – octubre 2025 (con seguimiento durante el bimestre y consolidación en diciembre)  
**Estado:** ✅ Completado

Las primeras conversaciones con INTA (Ing. Martín Mosciaro, Estación Experimental Agropecuaria Salta/Jujuy) y el director del trabajo final comenzaron en septiembre/octubre de 2025, continuaron durante todo el bimestre y cerraron con una reunión de consolidación en diciembre de 2025 para confirmar el plan de trabajo definitivo.

**Resultados:**

- INTA revisó y aprobó el plan de proyecto.
- Se acordó el dominio del problema: detección y clasificación de árboles individuales en imágenes LiDAR de bosque nativo (Yungas, Jujuy).
- Se definió la fuente de datos principal: vuelos LiDAR con datos de campo asociados (shapefiles de copas y árboles medidos a campo).
- Se estableció un cronograma de entrega de datos en etapas (~48 árboles en primera entrega, ~300 a fin de abril, ~300 más en mayo).

**Próximos pasos acordados (post Sprint 0):**

Los pasos relativos a la incorporación del dataset real se dejaron para Sprint 1 una vez clarificado el alcance del charter. En esa reunión también se acordó que los datos de campo incluirían especie (código), DAP (perímetro a la altura del pecho) y altura de fuste.

---

## Sprint 1 — Familiarización y setup técnico

### 3. Familiarización con herramientas

**Período:** Sprint 1  
**Estado:** ✅ Completado

El objetivo de este bloque fue configurar el entorno de trabajo y evaluar las herramientas disponibles para procesamiento de nubes de puntos LiDAR, antes de definir el stack técnico del pipeline.

#### 3.1 Exploración en R / lidR

Se realizó una demo en R utilizando el paquete `lidR` con datos del workshop de la UNJu (archivos `Taller UNJu.las` y `Pasto.las`). Esta exploración fue compartida con INTA para validar el setup inicial.

Herramientas evaluadas:
- `lidR` (R): lectura, visualización y primeras métricas de nubes de puntos; algoritmos de segmentación individual de copas (Li2012, Dalponte2016)  
- `renv`: gestión de entorno reproducible en R

La exploración mostró que lidR provee algoritmos de segmentación de copas maduros y bien documentados, pero el ecosistema de integración con modelos de IA/ML (PyTorch, scikit-learn) es más limitado que en Python.

#### 3.2 Exploración en Python (laspy / PDAL / pdal)

En paralelo se exploraron las herramientas Python para el mismo tipo de procesamiento:

| Herramienta | Función |
|---|---|
| `laspy` | Lectura/escritura de archivos `.las` / `.laz` en Python |
| `PDAL` | Pipeline declarativo (JSON) para filtros, reproyección, tiling, denoising |
| `pdal` (Python binding) | Ejecución de pipelines PDAL desde Python |
| `shapely` | Operaciones espaciales vectoriales (point-in-polygon, índice STRtree) |
| `pyproj` | Reproyección de coordenadas / manejo de CRS |

#### 3.3 Decisión del stack

Se optó por **Python + PDAL + laspy** como stack principal del pipeline por:

1. **Integración con ML:** el ecosistema Python (PyTorch, scikit-learn, numpy) es el estándar para entrenar modelos de clasificación sobre nubes de puntos.
2. **DVC / MLOps:** herramientas de reproducibilidad como DVC y la integración con DagsHub tienen primera clase en Python.
3. **Mantenibilidad:** un solo stack de lenguaje reduce la carga cognitiva y simplifica el CI/CD.

El código R de exploración se conserva en `lab/` como referencia.

---

### 4. Investigación de pipelines en soluciones IA

**Período:** Sprint 1  
**Estado:** ✅ Completado  
**Prioridad:** Urgente

Se revisó bibliografía y recursos técnicos sobre pipelines de IA aplicados a datos forestales y LiDAR. El objetivo fue identificar enfoques probados en la literatura antes de diseñar la arquitectura del modelo.

#### 4.1 Recursos revisados

- **Forest Data Processing with AI** (PDF adjunto en ticket [86ae98udk](https://app.clickup.com/t/86ae98udk)): revisión de pipelines para datos forestales incluyendo segmentación de copas, clasificación de especies y estimación de biomasa con deep learning sobre nubes de puntos.
- **IA Resources — Student Annual Project** (PDF adjunto en ticket [86ae98udk](https://app.clickup.com/t/86ae98udk)): guía de recursos de IA orientada a proyectos académicos de un año, con referencias a arquitecturas de point cloud (PointNet, PointNet++, DGCNN) y benchmarks en datasets forestales.

#### 4.2 Enfoques identificados

| Enfoque | Descripción | Relevancia para este proyecto |
|---|---|---|
| **Clasificación punto a punto** | Cada punto recibe una clase (suelo, vegetación baja, copa) | Útil para pre-procesamiento / denoising, menos para clasificación de especie |
| **Segmentación de instancias** | Detección de árboles individuales mediante DBSCAN o algoritmos CHM-based | Necesario como paso previo antes del clasificador de especie |
| **Point cloud deep learning (PointNet++)** | Clasificación de nubes de puntos por árbol individual | Enfoque central del proyecto |
| **Feature engineering clásico + ML** | Extracción de métricas LiDAR (percentiles de Z, densidad, retornos) + Random Forest / XGBoost | Baseline sólido, menor exigencia de datos etiquetados |

#### 4.3 Decisiones técnicas derivadas

1. **Arquitectura objetivo:** PointNet++ (o variante) para clasificación de especie por árbol individual, dado el tamaño pequeño del dataset y la naturaleza irregular de los puntos.
2. **Baseline imprescindible:** Random Forest sobre features estadísticas LiDAR (percentiles de altura, intensidad, densidad) para comparación. No requiere GPU y es interpretable.
3. **Pipeline en dos fases:**
   - Fase 1 (ingesta + features): DVC, ejecutable en CPU.
   - Fase 2 (entrenamiento): configurable para GPU, con experimentos rastreados en DagsHub.

---

### 5. Configuración de la estructura de carpetas y pipeline (HU1)

**Período:** Sprint 1 (depende del EDA)  
**Estado:** ✅ Completado  

Este bloque implementó la arquitectura MLOps del proyecto:

#### 5.1 Repositorio y gestión de dependencias

- **Repositorio:** `CEIA-lidar-tree-detection` (este repo)
- **Gestión de dependencias:** `uv` con `pyproject.toml`
- **Versionado de datos:** DVC con backend en DagsHub

#### 5.2 Estructura de datos

```
forest_lidar_pipeline/data/
├── 01_raw/          # Archivos .las crudos (inmutable)
├── 01_raw_tiles/    # Tiles .laz (100×100m, 15m overlap)
├── 02_external/     # Shapefiles INTA (Copa.shp, Arboles.shp)
├── 03_interim/      # Tiles denoised (cleaned_tiles/)
├── 04_features/     # Tensores para deep learning (futuro)
├── 05_models/       # Checkpoints y artefactos de entrenamiento (futuro)
└── 06_reporting/    # Reportes JSON del pipeline
```

Diseño guiado por el principio de **inmutabilidad de datos crudos**: cada stage escribe en su propio directorio de salida, nunca modifica el input.

#### 5.3 Pipeline DVC

El archivo `dvc.yaml` define los stages en orden:

```
tiling → eda → denoise → ingest_labels → consistency_check
```

Parámetros configurables centralizados en `params.yaml` (CRS, tile_size, overlap, filtros de ruido, thresholds de consistencia).

#### 5.4 Integración con DagsHub

El remoto de DVC apunta a DagsHub para:
- Versionado de datos binarios (tiles, reportes)
- Tracking de experimentos (MLflow compatible)
- Visibilidad del pipeline para el director y INTA

Para detalles de configuración: ver [forest_lidar_pipeline/DVC_GUIDE.md](../../forest_lidar_pipeline/DVC_GUIDE.md)

---

## 6. Tickets de referencia

| Sprint | Ticket | Nombre | Estado |
|---|---|---|---|
| Sprint 0 | [86adb56tx](https://app.clickup.com/t/86adb56tx) | Redacción del plan de proyecto (charter) | ✅ Closed |
| Sprint 0 | [86adb56uj](https://app.clickup.com/t/86adb56uj) | Conversaciones iniciales con INTA y director | ✅ Closed |
| Sprint 1 | [86adb56vt](https://app.clickup.com/t/86adb56vt) | Familiarización con herramientas (PDAL, laspy, lidR) | ✅ Closed |
| Sprint 1 | [86ae98udk](https://app.clickup.com/t/86ae98udk) | Investigación de pipelines en soluciones IA | ✅ Closed |
| Sprint 1 | [86adb56w6](https://app.clickup.com/t/86adb56w6) | Configurar estructura de carpetas y config (HU1) | ✅ Closed |

---

## 7. Navegación cruzada

- Decisiones de arquitectura y trade-offs: [design_decisions.md](design_decisions.md)
- Evolución por sprints y métricas: [development_timeline.md](development_timeline.md)
- Relato del avance: [../informes/2026-05-22-informe-avance-01.md](../informes/2026-05-22-informe-avance-01.md)
