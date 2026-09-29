# Cierre

> Acta de cierre de la primera versión (septiembre de 2026). Rama `feat/cierre-proyecto` sobre `main`.

## Objetivos frente a logros (HU1–HU8)

| HU | Estado | Resultado verificable |
|---|---|---|
| HU1 Carga y validación | Cumple | 54/54 teselas, 38 etiquetas vinculadas a 7,0 m |
| HU2 Normalización y suelo/vegetación | Parcial | DTM 52/54 (2 bordes sin celdas válidas); DSM 54/54 |
| HU3 Segmentación | Parcial | 98,61 % asignado; validación recall 0,851, precisión 0,784 (< 0,80) |
| HU4 Resumen por sitio | Cumple | 2.442 individuos, 44,14 ind/ha, cobertura neta 63,07 %, consistencia HU3–HU4 0,0 % |
| HU5 Features y diccionario | Cumple | 2.442/2.442 sin faltantes; 27 estructurales + 84 RGB |
| HU6 Decisión RGB | Cumple | Rechazado: −16,63 pp bajo el umbral +2,0 |
| HU7 Grupo (2 clases) | Parcial | CV 0,705 ±0,109 (umbral 0,70); hold-out 26/12 en 0,580 |
| HU8 Especie (5 clases) | Parcial | CV 0,544 (mínimo 0,50, aspirado 0,60); hold-out 0,611 no representativo; informe de factibilidad entregado |

## Matices que condicionan la lectura

- **Familia frente a grupo.** El Charter pide clasificación a nivel familia (hasta 6 categorías); lo implementado y medido es el grupo ecológico binario (Dominante/Subdominante) como proxy operativo acordado, y especie con 5 clases para HU8.
- **HU7 no alcanza el umbral en hold-out** (0,580 < 0,70); solo en validación cruzada (0,705). El valor de referencia para decisiones es el de la zona norte.
- **HU8 no es aprendible con n=38** (HAIM y ANCO con un ejemplar); se entrega factibilidad y plan de muestreo (mínimo 58 árboles, diez por especie prioritaria).
- **Varianza por semillas.** RF tuneado con semillas 42/1/7/123: grupo 0,682 ±0,037, especie 0,457 ±0,052 (`seed_variance_report.json`). HU7 es limítrofe según la semilla; el 0,705 reportado corresponde a semilla 42.

## Entregado

Pipeline DVC de 59 etapas reproducible por script (`forest_lidar_pipeline/`), predicciones por árbol en CSV/Parquet más GeoPackage (2.442) y LAZ por árbol, reporte consolidado, SHAP, análisis de errores, 7 CLI más un regenerador de proyecto QGIS en `herramientas/scripts/` y el proyecto QGIS de 5 capas, y esta wiki.

## Continuidad

Ver [recomendaciones](recomendaciones.md): mantenimiento, uso de las herramientas y cómo darle provecho (muestreo, umbrales de confianza, revisión humana).
