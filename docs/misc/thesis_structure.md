# Estructura sugerida de tesis

> Last Updated: 2026-06-05
> Purpose: mapear capitulos de tesis con documentacion ya existente y detectar brechas.

---

## Mapa capitulo -> fuente

| Capitulo propuesto | Contenido | Fuente principal |
|---|---|---|
| 1. Introduccion y problema | contexto forestal, motivacion, objetivos, alcance | [../00_contexto/metodologia.md](../00_contexto/metodologia.md) |
| 2. Marco metodologico | pipeline general, decisiones de arquitectura | [../00_contexto/design_decisions.md](../00_contexto/design_decisions.md) |
| 3. Datos y preprocesamiento | ingesta, consistencia, clasificacion, HAG | [../01_ingestion/metodologia.md](../01_ingestion/metodologia.md), [../02_classification/metodologia.md](../02_classification/metodologia.md), [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md) |
| 4. Rasterizacion y segmentacion | DTM/DSM, VWF+Watershed, consolidacion IDs | [../05_rasterization/metodologia.md](../05_rasterization/metodologia.md), [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md) |
| 5. Resultados y validacion | metricas formales, arboles detectados, quality checks | [../reporting/outputs_reference.md](../reporting/outputs_reference.md), [2026-05-22-informe-avance-01.md](2026-05-22-informe-avance-01.md) |
| 6. Resumen por sitio y aplicabilidad | densidad, cobertura, salidas geoespaciales | [../06_site_summary/site_summary.md](../06_site_summary/site_summary.md) |
| 7. Discusion y trabajo futuro | limites, trade-offs, roadmap | [../00_contexto/design_decisions.md](../00_contexto/design_decisions.md), [../00_contexto/development_timeline.md](../00_contexto/development_timeline.md) |
| 8. Conclusiones | aportes, reproducibilidad, transferencia | sintesis transversal de docs anteriores |

---

## Brechas detectadas para escritura final

1. Marco teorico academico (estado del arte formal con citas) todavia no esta consolidado en un unico documento.
2. Seccion de comparacion con literatura (benchmarks externos) requiere tabla dedicada.
3. Seccion economica/operativa (costos de ejecucion, tiempos, hardware) necesita cuantificacion sistematica.

---

## Material ya listo para anexos

- Esquemas de reportes y contratos JSON: [../reporting/outputs_reference.md](../reporting/outputs_reference.md)
- Informe de avance: [2026-05-22-informe-avance-01.md](2026-05-22-informe-avance-01.md)
- Producto geoespacial final: `trees.gpkg` (documentado en metodologias HU5/HU4)

---

## Propuesta de orden de redaccion

1. Capitulo 3 (Datos y preprocesamiento)
2. Capitulo 4 (Rasterizacion y segmentacion)
3. Capitulo 5 (Resultados y validacion)
4. Capitulo 2 (Marco metodologico)
5. Capitulo 7 (Discusion)
6. Capitulos 1 y 8 (Introduccion y conclusiones)

Este orden acelera redaccion porque parte de contenido tecnico ya consolidado.
