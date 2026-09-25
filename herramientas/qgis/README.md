# QGIS — Bosque Yuto (sin datos, lee del pipeline)

Abrir `INTA_Bosque_Yuto.qgz` en QGIS 3.28+. Las 3 capas apuntan por ruta relativa a
`forest_lidar_pipeline/data/06_reporting/` (se generan al correr el pipeline, no se copian aquí).

## Capas

* `species_predictions.gpkg|layername=predictions` — Dominante / Subdominante + probabilidades
* `trees.gpkg|layername=apices` — 2442 ápices detectados
* `site_summary_tiles.geojson` — 54 teselas con densidad y cobertura

## Estilos

* `estilos/dominante_subdominante.qml` — verde Dominante, naranja Subdominante
