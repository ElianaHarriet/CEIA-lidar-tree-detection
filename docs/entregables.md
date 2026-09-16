# Entregables

> Archivos listos en `forest_lidar_pipeline/data/06_reporting/` con sistema EPSG:5346 y 2442 árboles para el monitoreo de 200 a 300 hectáreas. Esta página explica qué contiene cada archivo, cómo abrirlo y cómo reproducirlo.

Esta guía está pensada para que el equipo pueda usar los resultados sin depender del equipo original y para que pueda cederlos a terceros con la documentación necesaria.

## Archivos incluidos

| Archivo | Tamaño aproximado | Contenido | Apertura recomendada |
|---|---|---|---|
| `species_predictions.gpkg` | 492 kilobytes con 2442 filas | Grupo ecológico por árbol con probabilidad por clase y geometría del ápice. HU7 con dominante y subdominante. | QGIS |
| `species_predictions_especie.gpkg` | 492 kilobytes con 2442 filas | Misma estructura para HU8 con cinco especies como borrador. | QGIS |
| `predicted_las/` | 2.443 archivos LAZ con 1,6 gigabytes en total | Un archivo por árbol con puntos etiquetados por identificador. Cada archivo conserva la altura sobre el suelo y el color. | CloudCompare con `laspy` |
| `predicted_las_especie/` | 2.443 archivos LAZ | Variante por especie. | Idem |
| `trees.gpkg` | 1,7 megabytes | Detección sin especie con capas de ápices y copas. | QGIS |
| `consolidated_report.json` con `20` kilobytes y `consolidated_report.md` con `4,7` kilobytes y cuatro imágenes de matrices | - | Resumen con validación cruzada `0,71`, prueba en zona desconocida `0,58`, precisión y exhaustividad por clase y entrenamiento con `38` en `0,97`. | Visor de texto o navegador |
| `error_analysis/errors.gpkg` con `96` kilobytes y `error_map.png` con `48` kilobytes | 12 árboles | Prueba con doce árboles con tipo de error por árbol. | QGIS |
| `shap_grupo/shap_values.parquet` con `80` kilobytes y `shap_bar.png` con `51` kilobytes | 38 por 111 | Relevancia de cada característica para el modelo. | Python |

## Apertura en QGIS en tres pasos

1. Abrir QGIS y elegir capa, añadir capa y vector, seleccionar `species_predictions.gpkg` y confirmar el sistema `EPSG:5346`.
2. En propiedades y simbología elegir categorizado por `predicted_species` con verde para dominante y naranja para subdominante.
3. En etiquetas elegir `prob_Dominante` con opacidad completa por encima de `0,7` y semitransparente entre `0,5` y `0,7`.

Para verificar sin QGIS:

```bash
ogrinfo forest_lidar_pipeline/data/06_reporting/species_predictions.gpkg -al -so | head -n 20
lasinfo forest_lidar_pipeline/data/06_reporting/predicted_las/10.laz | head -n 20
```

## Archivos por árbol

La herramienta `export_predicted_las` genera un LAZ por árbol, desde `10.laz` hasta `2443.laz`. Cada archivo conserva los puntos con los campos de identificador de árbol, altura sobre el suelo y color. Resulta útil para auditar copas entre `15` y `20` metros, que concentran el `62` por ciento de los errores.

```bash
uv run python steps/08_model/export_predicted_las.py --input data/06_reporting/trees.gpkg --output data/06_reporting/predicted_las
```

## Resumen del sitio y características por árbol

* `site_summary_table.csv` con densidad cercana a `60` individuos por hectárea y cobertura cercana a `380` metros cuadrados entre `15` y `19` metros.
* `tree_features.parquet` con `27` variables y `tree_features_with_rgb.parquet` con `111` variables por árbol, junto con `features_dictionary.yaml` con `19` kilobytes, listos para entrenar un modelo propio con `Random Forest`.

## Reproducción de los entregables

```bash
cd forest_lidar_pipeline
uv run dvc repro export_predictions        # GPKG de HU7
uv run dvc repro export_predictions_especie # GPKG de HU8
uv run dvc repro export_predicted_las      # LAZ por árbol
uv run dvc repro generate_consolidated_report analyze_errors explain_shap_grupo
```

## Herramientas listas para usar

La carpeta `herramientas/` reúne una versión liviana de los entregables y también una muestra de los intermedios para que público técnico y no técnico los aproveche sin instalar el pipeline:

* **Finales para no técnico:** `herramientas/qgis/INTA_Bosque_Yuto.qgz` y `herramientas/viewer/index.html` con `trees.gpkg` `species_predictions.gpkg` `site_summary_tiles.geojson` y `4` imágenes con `spatial_coverage` `confusion` `shap_bar` `error_map`.
* **Intermedios como muestra:** `herramientas/intermedio/dtm_sample.tif` `dsm_sample.tif` `chm_sample.tif` con `65` por `65` celdas y `herramientas/qgis/muestra_laz/` con `2` `LAZ` con altura sobre el suelo.
* **Para técnico:** `herramientas/scripts/` con `inspect_tree.py` `compare_models.py` `export_subset.py` `inspect_intermedio.py` y `herramientas/dashboards/app.py` con `Streamlit` con `Mapa` `Tabla` `SHAP` `Errores`, y `herramientas/notebooks/` con `01` no técnico y `02` y `03` técnico.

Ver `herramientas/README.md` para el detalle de cada carpeta.

## Cesión a terceros

Para ceder los resultados de forma ordenada se sugiere comprimir en un único archivo el GeoPackage de predicciones, el reporte consolidado en markdown, el mapa de errores, el gráfico de importancia y el README de entrega. La propiedad de los datos corresponde a la institución y la publicación requiere permiso previo, con licencia `CC BY` cuando corresponda.

Ver la página de [Operación](operacion.md) para el flujo con `dvc repro`.

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
