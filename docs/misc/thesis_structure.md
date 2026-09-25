# Estructura sugerida de tesis

> **Documento archivado - plan de trabajo de junio de 2026. Conservado por historial.**
>
> Propuesta histórica de estructura de tesis. No forma parte de la entrega; se conserva por trazabilidad.

> Última actualización: septiembre de 2026 (archivado; original 5 de junio de 2026)
> Propósito: mapear capítulos de tesis con documentación ya existente y detectar brechas.

---

## Mapa capítulo a fuente

| Capítulo propuesto | Contenido | Fuente principal |
|---|---|---|
| 1. Introducción y problema | contexto forestal, motivación, objetivos, alcance | [../00_contexto/metodologia.md](../00_contexto/metodologia.md) |
| 2. Marco metodológico | pipeline general, decisiones de arquitectura | [../00_contexto/design_decisions.md](../00_contexto/design_decisions.md) |
| 3. Datos y preprocesamiento | ingesta, consistencia, clasificación, HAG | [../01_ingestion/metodologia.md](../01_ingestion/metodologia.md), [../02_classification/metodologia.md](../02_classification/metodologia.md), [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md) |
| 4. Rasterización y segmentación | DTM/DSM, VWF+Watershed, consolidación de ID | [../05_rasterization/metodologia.md](../05_rasterization/metodologia.md), [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md) |
| 5. Resultados y validación | métricas formales, árboles detectados, controles de calidad | [../reporting/outputs_reference.md](../reporting/outputs_reference.md), [2026-05-22-informe-avance-01.md](../informes/2026-05-22-informe-avance-01.md) |
| 6. Resumen por sitio y aplicabilidad | densidad, cobertura, salidas geoespaciales | [../06_site_summary/site_summary.md](../06_site_summary/site_summary.md) |
| 7. Discusión y trabajo futuro | límites, contrapartidas, hoja de ruta | [../00_contexto/design_decisions.md](../00_contexto/design_decisions.md), [../00_contexto/development_timeline.md](../00_contexto/development_timeline.md) |
| 8. Conclusiones | aportes, reproducibilidad, transferencia | síntesis transversal de documentos anteriores |

---

## Brechas detectadas para escritura final

1. Marco teórico académico (estado del arte formal con citas) todavía no está consolidado en un único documento.
2. Sección de comparación con literatura (benchmarks externos) requiere tabla dedicada.
3. Sección económica/operativa (costos de ejecución, tiempos, hardware) necesita cuantificación sistemática.

---

## Material ya listo para anexos

- Esquemas de reportes y contratos JSON: [../reporting/outputs_reference.md](../reporting/outputs_reference.md)
- Informe de avance: [2026-05-22-informe-avance-01.md](../informes/2026-05-22-informe-avance-01.md)
- Producto geoespacial final: `trees.gpkg` (documentado en metodologías HU5/HU4)

---

## Propuesta de orden de redacción

1. Capítulo 3 (Datos y preprocesamiento)
2. Capítulo 4 (Rasterización y segmentación)
3. Capítulo 5 (Resultados y validación)
4. Capítulo 2 (Marco metodológico)
5. Capítulo 7 (Discusión)
6. Capítulos 1 y 8 (Introducción y conclusiones)

Este orden acelera la redacción porque parte del contenido técnico ya está consolidado.
