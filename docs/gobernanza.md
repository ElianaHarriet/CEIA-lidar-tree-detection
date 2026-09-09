
# Gobernanza

> Esta página resume la gobernanza de datos, la ética y la gestión de riesgos con base en la planificación de octubre de 2025. La propiedad de los datos corresponde al equipo técnico y los resultados pueden publicarse con permiso previo.

## Ética y cumplimiento

* **Propiedad:** los datos LiDAR y de campo pertenecen a la institución y se usan con permiso previo. La publicación de resultados requiere autorización.
* **Privacidad:** los archivos con información de acceso al cluster se excluyen del repositorio mediante `.gitignore`.
* **Sesgo:** con 38 árboles etiquetados, dos especies con un solo ejemplar no pueden evaluarse de forma confiable. La agrupación en dominante con 23 y subdominante con 15 mitiga el desbalance.
* **Reproducibilidad:** el pipeline con 43 etapas, los archivos `params.yaml`, `dvc.lock` y `uv.lock` y el plan de commits garantizan la trazabilidad.

## Gestión de riesgos

| Riesgo | Prob | Impacto | Mitigación `n=38` |
|---|---|---|---|
| `datos insuficientes n<50` | alto | alto `0.70→0.580` | `holdout 26/12` `SHAP 38×111` `factibilidad n≥58` |
| `desbalance HAIM/ANCO n=1` | alto | alto `F1 0` | `grupo 23/15` `balanced_subsample` `grupo` no `familia` `1:1` |
| `varianza folds 0.109` | medio | medio | `spatial Y-contig 13/13/12` `fold2 Norte 0.580` documentado |
| `F1 bajas minoritarias` | alto | medio | `per-class P/R` `CM` `error_map tile (4,3) 67%` |
| `segmentación over/under` | medio | medio | `VWF+watershed F1 0.816` `validate_segmentation` |
| `GPU Mendieta` | medio | bajo | `gpu_available false` placeholder `deploy_pointnet.sh --watch` `retry_fetch` |

## Planificación y Gantt

| Sprint | HU | SP | Estado |
|---|---|---|---|
| 11 `SHAP grupo reportes` | HU7 `0.705` HU8 `0.543` | 21+34 | `Done` `feat/shap-grupo-reportes #46` `08046ad` |
| **12.0 Reorganización y wiki con Sphinx** | documentación con búsqueda | 8 | `WIP feat/repo-reorg-wiki` con `Sphinx` y `7` capítulos |
| 12 `Cierre tesis` | `taller 5 caps` | 8 | `pending` `Ch1→Ch5` `ética` `gantt 12/2026` |

El plan considera 600 horas de trabajo con sprints alineados a la metodología CRISP-DM. La defensa está prevista para diciembre de 2026. La bitácora en `gestion_de_proyectos/plan` mantiene el diagrama de Gantt actualizado.

## Uso de los entregables

Los archivos finales permiten reproducir el flujo, modificar la definición de grupos en `taxonomy.yaml` y ceder los resultados a terceros. El monitoreo semestral de 200 a 300 hectáreas puede repetirse con el mismo pipeline sin depender del equipo original.

Ver [Entregables](entregables.md) y [Pipeline](pipeline.md).
