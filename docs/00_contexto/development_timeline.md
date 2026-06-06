# Timeline de desarrollo

> Last Updated: 2026-06-05
> Purpose: registrar la evolucion del proyecto desde charter hasta pipeline HU4/HU5 productivo.

---

## Vista general

| Sprint / bloque | Resultado principal |
|---|---|
| Sprint 0 | Definicion de alcance con INTA + charter aprobado |
| Sprint 1 | Setup tecnico (Python + DVC + uv) y arquitectura de datos |
| Sprint 2 | Ingestion del primer dataset real + controles de consistencia |
| Sprint 3 | Clasificacion operativa (0/2/7) + normalizacion HAG |
| Sprint 4 | Rasterizacion DTM/DSM y mejoras de robustez |
| Sprint 5 | Segmentacion VWF+Watershed, validacion formal y site summary |

---

## Sprint 0 (planificacion)

### Entregables

- Charter del proyecto aprobado.
- Alineacion con stakeholders (INTA, direccion academica).
- Definicion inicial de entregas de datos de campo.

### Decisiones clave

- Enfoque por etapas reproducibles con trazabilidad documental.
- Objetivo tecnico: deteccion de arbol individual como requisito previo a clasificacion de especie.

---

## Sprint 1 (setup y exploracion)

### Entregables

- Estructura de repo y pipeline base.
- EDA inicial sobre datasets demo y herramientas R/Python.
- Integracion DVC + remotos.

### Decisiones clave

- Stack definitivo: Python + PDAL/laspy + DVC + uv.
- Patron de reportes JSON por stage para handoff y QA.

---

## Sprint 2 (ingesta real)

### Entregables

- Pipeline de ingesta end-to-end sobre `IA LIDAR Data 001.las`.
- Reconciliacion `Copa.shp` vs `Arboles.shp`.
- Reportes de denoise, labels y consistencia en `data/06_reporting`.

### Riesgos / bloqueadores resueltos

- Correccion de CRS objetivo a EPSG:5346.
- ID huerfano en arbol 48 documentado sin bloquear pipeline.

---

## Sprint 3 (clasificacion + normalizacion)

### Entregables

- Stage `classify_ground_veg` con contrato estable de salida.
- Auditoria de baseline de suelo (`ground_baseline_report.json`).
- Normalizacion HAG con autodeteccion para tiles ya normalizados.

### Decisiones clave

- Reutilizar clasificacion de proveedor (INTA) en lugar de reclasificar desde cero.
- Separar estado `WARNING` de `ERROR` para robustez operativa.

---

## Sprint 4 (rasterizacion)

### Entregables

- DTM por TIN interpolation.
- DSM por Max-Z binning + gap-fill.
- Limpieza automatica de intermedios clasificados.

### Resultados

- DTM: 52 OK / 2 WARNING (bordes).
- DSM: 54 OK.

---

## Sprint 5 (segmentacion y consolidacion)

### Entregables

- Migracion de LMF tile-mean a VWF pixel-level + Watershed.
- Validacion formal contra `Copa.shp`.
- Consolidacion de IDs globales + deduplicacion de bordes.
- Producto final `trees.gpkg` + resumen por sitio.

### Evolucion de metricas (validacion formal)

| Version | Recall | Precision | F1 |
|---|---:|---:|---:|
| v1 (LMF tile-mean) | 0.9574 | 0.3169 | 0.4762 |
| v2 (VWF + Watershed) | 0.8511 | 0.7843 | 0.8163 |

### Hitos cuantitativos

- 2671 arboles detectados antes de deduplicacion.
- 2442 arboles unicos en salida consolidada.

---

## Lecciones de gestion tecnica

1. El patron de sentinels JSON evita acoplamientos fragiles entre stages.
2. Las decisiones de estado (`OK/WARNING/ERROR`) impactan tanto como el algoritmo.
3. La deduplicacion cross-tile debe tratarse como parte del core del pipeline.
4. Documentar decisiones en paralelo al codigo acelera la escritura de tesis.

---

## Referencias

- [metodologia.md](metodologia.md)
- [design_decisions.md](design_decisions.md)
- [../01_ingestion/metodologia.md](../01_ingestion/metodologia.md)
- [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md)
- [../informes/2026-05-22-informe-avance-01.md](../informes/2026-05-22-informe-avance-01.md)
