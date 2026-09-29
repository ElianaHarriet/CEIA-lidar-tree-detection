# Recomendaciones

> Mantenimiento del proyecto, uso de las herramientas y cómo darle provecho. Primera versión, septiembre de 2026.

## Mantenimiento

- Re-ejecutar con `uv run dvc repro` desde `forest_lidar_pipeline/`; el pipeline termina con `Everything up to date` cuando no hay cambios.
- El entrenamiento de PointNet++ requiere GPU (Mendieta, `unc/deploy_pointnet.sh`); en CPU las etapas `*_pointnet` y `predict_pointnet*` no regeneran el checkpoint (ver [operación](operacion.md)).
- Los hiperparámetros ejecutados viven en `params.yaml` (`train.final_eval` para hold-out y train-all, `train.baselines` para el resto); no hay valores ocultos en `dvc.yaml`.
- Versionar datos y modelos con DVC antes de publicar; los datos crudos son propiedad de INTA Yuto.

## Uso de las herramientas

Desde la raíz del repo, sobre los resultados de `forest_lidar_pipeline/data/06_reporting/`:

```bash
# Un árbol puntual (campo o auditoría)
uv run --with pandas --with geopandas --with pyarrow python herramientas/scripts/inspect_tree.py --tree-id 3

# Filtrar para marcación o muestreo (ej: dominantes confiables y altos)
uv run --with geopandas python herramientas/scripts/filter_trees.py --grupo Dominante --min-prob 0.7 --min-height 10 --output marca.gpkg

# Resumen por tesela para planificar parcelas
uv run --with geopandas python herramientas/scripts/site_summary.py --output resumen.csv

# Comparar modelos antes de un informe
uv run python herramientas/scripts/compare_models.py --level grupo --metric macro_f1

# Recorte espacial para llevar a campo (QGIS o GPS)
uv run --with geopandas python herramientas/scripts/export_subset.py --bbox "4444228,7514370,4445029,7515033" --output subset.gpkg
```

El proyecto `herramientas/qgis/INTA_Bosque_Yuto.qgs` abre en QGIS 3.44+ y lee los resultados por ruta relativa (primero correr el pipeline). Arrancá haciendo Zoom to Layer: el fondo orthoimage y los 2442 puntos de clasificación se superponen.

## Cómo darle provecho

- **Muestreo.** Para una HU8 estable (macro-F1 > 0,60) juntar al menos 58 árboles con un mínimo de diez por especie prioritaria, priorizando HAIM y ANCO (hoy con un ejemplar cada una). Detalle en `08_model/HU8_factibilidad.md`.
- **Umbrales de confianza.** Usar `prob_Dominante`/`prob_Subdominante` para derivar a revisión manual las predicciones con probabilidad baja (el modelo es apoyo, no sistema autónomo).
- **Revisión humana.** Validar en campo las teselas donde el modelo falla más (ver `error_analysis/`), y re-entrenar cuando se sumen etiquetas nuevas.
- **RGB.** No integrar salvo mejora medida ≥ 2 pp en macro-F1 (hoy resta 16,63 pp); repetir la ablación si cambian el sensor o la campaña.
- **Nuevas campañas.** Cada vuelo nuevo requiere re-ejecutar el pipeline completo y revalidar el hold-out espacial antes de usar las predicciones.
- **Proxy grupo→familia.** El modelo clasifica grupo ecológico binario, no las ≤6 familias del Charter; validar con INTA que el proxy cubre sus decisiones antes de usarlo en inventarios oficiales.
