# Gobernanza

> Esta página resume la gobernanza de datos, la ética y la gestión de riesgos con base en la planificación de octubre de 2025. La propiedad de los datos corresponde al equipo técnico y los resultados pueden publicarse con permiso previo.

## Ética y cumplimiento

* **Propiedad:** los datos LiDAR y de campo pertenecen a la institución y se usan con permiso previo. La publicación de resultados requiere autorización.
* **Privacidad:** los archivos con información de acceso al clúster se excluyen del repositorio mediante `.gitignore`.
* **Sesgo:** con 38 árboles etiquetados, dos especies con un solo ejemplar no pueden evaluarse de forma confiable. La agrupación en dominante con 23 y subdominante con 15 mitiga el desbalance.
* **Reproducibilidad:** el pipeline con alrededor de 30 etapas definidas en `dvc.yaml`, los archivos `params.yaml`, `dvc.lock` y `uv.lock` y el plan de commits garantizan la trazabilidad.

## Gestión de riesgos

La siguiente tabla resume los riesgos principales para el conjunto de 38 árboles etiquetados y su mitigación. Las probabilidades e impactos se expresan en escala cualitativa.

| Riesgo | Probabilidad | Impacto | Mitigación con n igual a 38 |
|---|---|---|---|
| Datos insuficientes con menos de 50 muestras | alta | alta con macro F1 de 0,70 en validación cruzada y 0,58 en prueba externa | partición externa con 26 para entrenamiento y 12 para prueba, análisis SHAP sobre 38 por 111 y análisis de factibilidad con mínimo de 58 |
| Desbalance con HAIM y ANCO con un ejemplar | alta | alta con F1 igual a 0 | agrupamiento en grupo con 23 y 15, ponderación balanced subsample, nivel grupo en lugar de familia con proporción uno a uno |
| Varianza entre pliegues con 0,109 | media | media | partición espacial contigua en Y con 13, 13 y 12, pliegue dos norte con 0,58 documentado |
| F1 baja en clases minoritarias | alta | media | métricas por clase con precisión y exhaustividad, matriz de confusión y mapa de errores por tesela (4, 3) con 67 por ciento |
| Segmentación con sobresegmentación o subsegmentación | media | media | VWF combinado con divisoria de aguas con F1 de 0,816 y validación en validate segmentation |
| Disponibilidad de GPU en Mendieta | media | baja | indicador gpu available en falso genera resultado transitorio, despliegue con deploy pointnet sh en modo watch y reintento con retry fetch |

## Planificación y Gantt

| Sprint | Historia | Puntos | Estado |
|---|---|---|---|
| 11 con SHAP por grupo y reportes | HU7 con 0,705 y HU8 con 0,543 | 21 más 34 | Completado en rama feat/shap-grupo-reportes con identificador 08046ad |
| 12 con reorganización y wiki | Documentación con búsqueda | 8 | Completado en septiembre de 2026, wiki con Sphinx y tema Furo operativa con búsqueda, siete capítulos en bitácora técnica. La rama feat/repo-reorg-wiki integra la reorganización. |
| 12 con cierre de tesis | Taller con cinco capítulos | 8 | Pendiente, capítulos uno a cinco, ética y Gantt con cierre en diciembre de 2026 |

El plan considera 600 horas de trabajo con sprints alineados a la metodología CRISP-DM. La defensa está prevista para diciembre de 2026. La bitácora en `gestion_de_proyectos/plan` mantiene el diagrama de Gantt actualizado.

## Uso de los entregables

Los archivos finales permiten reproducir el flujo, modificar la definición de grupos en `taxonomy.yaml` y ceder los resultados a terceros. El monitoreo semestral de 200 a 300 hectáreas puede repetirse con el mismo pipeline sin depender del equipo original.

Ver [Entregables](entregables.md) y [Pipeline](pipeline.md).
