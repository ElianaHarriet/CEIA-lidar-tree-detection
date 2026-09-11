# Decisiones de diseño

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este documento registra las decisiones técnicas clave del pipeline *LiDAR* para bosque nativo, con alternativas evaluadas y compromisos asociados. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR* mediante un umbral de 7,0 metros. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. Tras segmentar 2442 árboles individuales, el pipeline genera tablas con 111 características y reportes auditables por etapa.

## Objetivos y alcance de este documento

* dejar trazabilidad de decisiones de *stack*, teselado, rasterización y segmentación;
* justificar parámetros de resolución y formatos de salida con criterios reproducibles;
* documentar el resultado del estudio de ablación RGB con métricas consolidadas de septiembre de 2026;
* servir como soporte para la memoria de tesis y para la operación futura del pipeline.

---

## 1. *Stack* técnico

### Decisión

Usar ***Python* + *DVC* + *uv*** como base del *pipeline*.

### Alternativas evaluadas

- *R* + *lidR* + *renv*
- *Python* + *Poetry*
- *Python* + *Conda*

### Justificación

1. Integración directa con librerías de *ML* y geoespacial usadas en el proyecto.
2. *DVC* ofrece DAG reproducible con artefactos versionables.
3. *uv* mejora tiempos de instalación y resolución y simplifica ejecución homogénea.

### Compromisos

- *lidR* tiene algoritmos forestales maduros, pero menor integración natural con el *stack* ya usado.
- *Poetry* y *Conda* tienen ecosistema amplio, pero con mayor costo operativo en este repositorio.

---

## 2. Procesamiento por teselas

### Decisión

Procesar por teselas de **100 x 100 m** con **15 m de solape**.

### Alternativas evaluadas

- Procesamiento monolítico del LAS completo
- Teselas más chicas (50 x 50 m)
- Teselas más grandes (200 x 200 m)

### Justificación

1. Balance entre memoria, paralelismo y costo de I/O.
2. Solape suficiente para evitar cortes de copa en bordes.
3. Favorece trazabilidad por tesela y *debugging* por reporte.

### Compromisos

- El solape genera duplicados y exige deduplicación posterior.
- Más teselas implican más artefactos y más pasos de consolidación.

---

## 3. Clasificación operativa (suelo y vegetación)

### Decisión

Reutilizar clasificación de proveedor (clases 0, 2 y 7), removiendo ruido clase 7.

### Alternativas evaluadas

- Reclasificar todo desde cero (*CSF* y *SMRF*)
- Mantener ruido clase 7 en etapas posteriores

### Justificación

1. Calidad de clasificación inicial suficiente para el alcance HU2 a HU5.
2. Evita retrabajo en etapas tempranas.
3. Reducir ruido mejora estabilidad en *DTM* y *DSM*.

### Compromisos

- Dependencia de la calidad de clasificación de origen.
- Menor control sobre errores de clasificación heredados.

---

## 4. Rasterización *DTM* y *DSM*

### Decisión *DTM*

**Interpolación con red irregular de triángulos** sobre puntos de suelo.

### Alternativas evaluadas

- *IDW*
- *Kriging*

### Justificación

1. Buen comportamiento con distribución irregular de puntos de suelo.
2. Método estándar en flujos forestales operativos.

### Decisión *DSM*

***Max-Z binning* vectorizado** con relleno de huecos opcional por red irregular de triángulos.

### Alternativas evaluadas

- *Mean-Z*
- *IDW* sobre nube completa

### Justificación

1. *Max-Z* preserva ápices y no diluye altura de canopia.
2. Implementación vectorizada eficiente para 54 teselas.

### Compromisos

- Sensible a valores atípicos altos si el filtrado previo es insuficiente.
- El relleno de huecos puede introducir suavizado en zonas con poca densidad.

Ambas capas se calculan a resolución de 2,0 metros y se escriben en formato *GeoTIFF* con sistema de referencia EPSG:5346.

---

## 5. Segmentación de árboles

### Decisión

Migrar de *LMF* con media por tesela a ***VWF* por píxel + *watershed* con marcadores**.

### Alternativas evaluadas

- *LMF* con media por tesela y asignación por radio fijo
- Métodos de *deep learning* por instancia

### Justificación

1. Mejora marcada de desempeño (F1 de referencia: 0,4762 a 0,8163).
2. Ventanas adaptativas por píxel reducen sobresegmentación en doseles mixtos.
3. *Watershed* sigue gradientes de *CHM* mejor que un radio constante.

### Compromisos

- Mayor cantidad de parámetros y ajuste.
- Persisten casos de sobresegmentación residual (precisión menor que 0,80 en validación formal).

---

## 6. Resoluciones espaciales

### Decisión

- *CHM* para segmentación: **0,5 m**
- *DTM* y *DSM* para preprocesamiento: **2,0 m**

### Alternativas evaluadas

- *CHM* 0,25 m o 1,0 m
- *DTM* y *DSM* 1,0 m o 5,0 m

### Justificación

1. 0,5 m en *CHM* mantiene detalle útil para detección de ápices.
2. 2,0 m en *DTM* y *DSM* estabiliza superficies y reduce ruido.

### Compromisos

- Resoluciones distintas requieren cuidado en interpretación cruzada.

---

## 7. Formatos de salida

### Decisión

Usar ***GeoPackage*** (`trees.gpkg`) para producto vectorial principal de árboles.

### Alternativas evaluadas

- *Shapefile*
- *GeoJSON* único de árboles
- Base *PostGIS*

### Justificación

1. Multi-capa (`apices` y `crowns`) en un solo archivo.
2. Sin límites históricos de *Shapefile* para campos y tamaños.
3. Portabilidad alta para uso con *QGIS* y *ArcGIS* y *scripts* en *Python*.

### Compromisos

- Menor legibilidad directa que *GeoJSON* en inspección manual.
- No ofrece capacidades de servidor como *PostGIS*.

---

## 8. Reportes *JSON* como contrato

### Decisión

Usar reportes *JSON* por etapa como contrato de entrega y control de calidad.

### Alternativas evaluadas

- Solo *logs* de consola
- Dependencias directas por carpetas sin *sentinels*

### Justificación

1. Facilita auditoría reproducible por etapa.
2. Permite automatizar validaciones por estado y marcas.
3. Reduce acoplamiento entre *scripts* y estructura interna de carpetas.

### Compromisos

- Requiere mantener esquema estable y documentado de reportes.

---

## 9. Ablación RGB (HU6)

### Decisión

**Mantener características RGB documentadas, sin superar el umbral de aceptación.** El estudio de ablación consolidado de septiembre de 2026 con *Random Forest* tuneado (`class_weight` en `balanced_subsample`, `max_depth` en 10, `min_samples_leaf` en 2, cinco particiones) arrojó una variación de **menos 16,63 puntos porcentuales en *macro-F1*** frente a características estructurales solas, por debajo del umbral de aceptación de 2 puntos. Por lo tanto `rgb_accepted` resulta falso según `consolidated_report.json`.

### Alternativas evaluadas

- No extraer características RGB (solo *LiDAR*): descartado por trazabilidad y por aporte exploratorio
- Extraer RGB sin balanceo de clases: mostró delta negativo (menos 1,85 puntos) por sesgo del *Random Forest* contra la clase mayoritaria
- Extraer RGB con *Random Forest* tuneado: seleccionado como configuración de referencia, aunque el resultado consolidado no supera el umbral

### Justificación

1. El estudio de ablación con 38 árboles vinculados a 7,0 metros (tres clases tras filtrar HAIM y ANCO por rareza, validación cruzada estratificada en cinco particiones, *Random Forest* tuneado) arrojó:
   - *macro-F1* solo estructural: 0,7238 con desvío 0,2613
   - *macro-F1* combinado (estructural más RGB): 0,5575 con desvío 0,1968
   - Variación de **menos 16,63 puntos**, por debajo del umbral de 2 puntos
2. Con 38 muestras el efecto de alta dimensionalidad (111 frente a 27 características) domina y la mejora por clase no resulta estable; SCLO y CAPA no mejoran de forma consistente en esta configuración
3. Tres características RGB (`gradient_b`, `corr_hag_b` y `saturation_mean`) aparecen entre las diez más importantes del modelo combinado, lo que indica señal espectral pero insuficiente para compensar el sobreajuste con pocas muestras
4. El resultado debe revalidarse cuando haya más etiquetas de campo y con modelos tridimensionales (*PointNet++*, HU7)

### Compromisos

- La limitación principal sigue siendo el tamaño muestral: 38 árboles es insuficiente para conclusiones robustas sobre RGB
- Solo tres especies sobreviven al filtro de rareza (HAIM y ANCO con menos de cinco muestras se excluyen)
- Las características RGB incrementan la dimensionalidad (111 frente a 27), aunque *Random Forest* es robusto a variables irrelevantes
- El hallazgo se reporta como no aceptado para el *pipeline* canónico y queda documentado para reevaluación con más datos

---

## 10. Tren de *commits* (Bloque 3)

### Decisión

Usar nueve *commits* atómicos en rama `feat/hu6-ablation-rgb`, cada uno con un cambio revisable de forma independiente (*spatial join* a entrenamiento de *Random Forest* a módulo de ablación a *pipeline* de entrenamiento a cableado de *DVC* a corrección de clases raras a calidad de código a documentación a `dvc.lock`).

### Alternativas evaluadas

- Un solo *commit* masivo con todo el Bloque 3

### Justificación

1. Facilita revisión por cambio individual.
2. Permite revertir parcialmente sin perder el resto del bloque.
3. Cada *commit* pasa las pruebas de `tests/08_model/` (38 pruebas).

---

## Referencias

- [metodologia.md](metodologia.md)
- [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md)
- [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md)
- [../05_rasterization/metodologia.md](../05_rasterization/metodologia.md)
- [../reporting/outputs_reference.md](../reporting/outputs_reference.md)

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
