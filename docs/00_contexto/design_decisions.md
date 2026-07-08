# Decisiones De Diseño

> **Last Updated:** 2026-07-07
> **Purpose:** registrar decisiones técnicas clave, alternativas evaluadas y trade-offs para soporte de tesis.

---

## 1. Stack técnico

### Decisión

Usar **Python + DVC + uv** como base del pipeline.

### Alternativas evaluadas

- R + lidR + renv
- Python + Poetry
- Python + Conda

### Justificación

1. Integración directa con librerías de ML y geoespacial usadas en el proyecto.
2. DVC ofrece DAG reproducible con artefactos versionables.
3. `uv` mejora tiempos de instalación/resolución y simplifica ejecución homogénea.

### Trade-offs

- lidR tiene algoritmos forestales maduros, pero menor integración natural con el stack ya usado.
- Poetry/Conda tienen ecosistema amplio, pero con mayor costo operativo en este repositorio.

---

## 2. Procesamiento por tiles

### Decisión

Procesar por tiles de **100 x 100 m** con **15 m de solape**.

### Alternativas evaluadas

- Procesamiento monolítico del LAS completo
- Tiles más chicos (50 x 50 m)
- Tiles más grandes (200 x 200 m)

### Justificación

1. Balance entre memoria, paralelismo y costo de I/O.
2. Solape suficiente para evitar cortes de copa en bordes.
3. Favorece trazabilidad por tile y debugging por reporte.

### Trade-offs

- El solape genera duplicados y exige deduplicación posterior.
- Más tiles implican más artefactos y más pasos de consolidación.

---

## 3. Clasificación operativa (suelo/no-suelo)

### Decisión

Reutilizar clasificación de proveedor (clases 0/2/7), removiendo ruido clase 7.

### Alternativas evaluadas

- Reclasificar todo desde cero (CSF/SMRF)
- Mantener ruido clase 7 en etapas downstream

### Justificación

1. Calidad de clasificación inicial suficiente para el alcance HU2-HU5.
2. Evita retrabajo en etapas tempranas.
3. Reducir ruido mejora estabilidad en DTM/DSM.

### Trade-offs

- Dependencia de la calidad de clasificación de origen.
- Menor control sobre errores de clasificación heredados.

---

## 4. Rasterización DTM/DSM

### Decisión DTM

**TIN interpolation** sobre puntos de suelo.

### Alternativas evaluadas

- IDW
- Kriging

### Justificación

1. Buen comportamiento con distribución irregular de puntos de suelo.
2. Método estándar en flujos forestales operativos.

### Decisión DSM

**Max-Z binning vectorizado** con gap-fill opcional por TIN.

### Alternativas evaluadas

- Mean-Z
- IDW sobre nube completa

### Justificación

1. Max-Z preserva ápices y no diluye altura de canopia.
2. Implementación vectorizada eficiente para 54 tiles.

### Trade-offs

- Sensible a outliers altos si el filtrado previo es insuficiente.
- Gap-fill puede introducir suavizado en zonas con poca densidad.

---

## 5. Segmentación de árboles

### Decisión

Migrar de LMF tile-mean a **VWF pixel-level + watershed marker-controlled**.

### Alternativas evaluadas

- LMF tile-mean + asignación por radio fijo
- Métodos de deep learning por instancia

### Justificación

1. Mejora marcada de desempeño (F1 de referencia: 0.4762 -> 0.8163).
2. Ventanas adaptativas por píxel reducen sobresegmentación en doseles mixtos.
3. Watershed sigue gradientes de CHM mejor que un radio constante.

### Trade-offs

- Mayor cantidad de parámetros y tuning.
- Persisten casos de sobresegmentación residual (precisión < 0.80 en validación formal).

---

## 6. Resoluciones espaciales

### Decisión

- CHM para segmentación: **0.5 m**
- DTM/DSM para preprocesamiento: **2.0 m**

### Alternativas evaluadas

- CHM 0.25 m o 1.0 m
- DTM/DSM 1.0 m o 5.0 m

### Justificación

1. 0.5 m en CHM mantiene detalle útil para detección de ápices.
2. 2.0 m en DTM/DSM estabiliza superficies y reduce ruido.

### Trade-offs

- Resoluciones distintas requieren cuidado en interpretación cruzada.

---

## 7. Formatos de salida

### Decisión

Usar **GeoPackage** (`trees.gpkg`) para producto vectorial principal de árboles.

### Alternativas evaluadas

- Shapefile
- GeoJSON único de árboles
- Base PostGIS

### Justificación

1. Multi-capa (`apices` y `crowns`) en un solo archivo.
2. Sin límites históricos de Shapefile para campos y tamaños.
3. Portabilidad alta para uso con QGIS/ArcGIS y scripts Python.

### Trade-offs

- Menor legibilidad directa que GeoJSON en inspección manual.
- No ofrece capacidades servidor como PostGIS.

---

## 8. Reportes JSON como contrato

### Decisión

Usar reportes JSON por stage como contrato de handoff y control de calidad.

### Alternativas evaluadas

- Solo logs de consola
- Dependencias directas por carpetas sin sentinels

### Justificación

1. Facilita auditoría reproducible por etapa.
2. Permite automatizar validaciones por estado/flags.
3. Reduce acoplamiento entre scripts y estructura interna de carpetas.

### Trade-offs

- Requiere mantener esquema estable y documentado de reportes.

---
## 9. Ablación RGB (HU6)

### Decisión

**Integrar features espectrales RGB** al pipeline de clasificación. El estudio de ablación con RF tuneado (`class_weight='balanced_subsample'`, `max_depth=10`, `min_samples_leaf=2`) mostró una mejora de **+12.78 pp en macro-F1** frente a features estructurales solas, superando ampliamente el umbral de aceptación de 2 pp.

### Alternativas evaluadas

- No extraer features RGB (solo lidar) — **descartado**
- Extraer RGB sin balanceo de clases — mostró delta negativo (−1.85 pp) por sesgo del RF contra la clase mayoritaria
- Extraer RGB con RF tuneado — **seleccionado**

### Justificación

1. El estudio de ablación con 36 árboles etiquetados (3 clases, 5-fold CV, RF tuneado) arrojó:
   - macro-F1 estructural: 0.5828
   - macro-F1 combinado: 0.7106
   - Mejora de **+12.78 pp**, muy por encima del umbral de 2 pp
2. La mejora es más notable en SCLO (la clase más abundante: de F1=0.27 a F1=0.60), que el RF sin `class_weight` clasificaba significativamente peor que las clases minoritarias
3. Cuatro features RGB (`ratio_rb`, `ratio_gb`, `corr_hag_b`, `saturation_mean`) aparecen entre las 10 más importantes en el modelo combinado
4. El RF sin hiperparámetros adecuados (`class_weight=None`, árboles sin poda) daba resultados engañosos donde RGB parecía empeorar la clasificación

### Trade-offs

- La limitación principal sigue siendo el tamaño muestral: 36 árboles es insuficiente para conclusiones robustas
- Solo 3 especies sobreviven al filtro de rareza (HAIM y ANCO con <5 muestras se excluyen)
- Las features RGB incrementan la dimensionalidad (111 vs 27), pero el RF es robusto a features irrelevantes
- Resultado debe re-validarse cuando haya más etiquetas de campo o con modelos 3D (PointNet++, HU7)

---

## 10. Tren de commits (Bloque 3)

### Decisión

Usar 9 commits atómicos en rama `feat/hu6-ablation-rgb`, cada uno con un cambio revisable de forma independiente (spatial join → RF training → ablation module → train pipeline → DVC wiring → rare-class fix → code quality → docs → dvc.lock).

### Alternativas evaluadas

- Un solo commit masivo con todo el Bloque 3

### Justificación

1. Facilita revisión por cambio individual.
2. Permite revertir parcialmente sin perder el resto del bloque.
3. Cada commit pasa los tests de `tests/08_model/` (38 tests).

---

## Referencias

- [metodologia.md](metodologia.md)
- [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md)
- [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md)
- [../05_rasterization/metodologia.md](../05_rasterization/metodologia.md)
- [../reporting/outputs_reference.md](../reporting/outputs_reference.md)
