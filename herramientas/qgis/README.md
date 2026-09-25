# QGIS — Bosque Yuto (sin datos, lee del pipeline)

Abrir `INTA_Bosque_Yuto.qgz` en QGIS 3.28+. Las 3 capas apuntan por ruta relativa a
`forest_lidar_pipeline/data/06_reporting/` (se generan al correr el pipeline, no se copian aquí).

## Capas

* `species_predictions` (Dominante verde / Subdominante naranja, categorizado por `predicted_species`, estilo incrustado en el proyecto)
* `trees` (ápices, puntos tenues de referencia)
* `tiles` (54 teselas, contorno gris)

## Archivos

* `INTA_Bosque_Yuto.qgs` es el canónico (texto, versionado); el `.qgz` se regenera desde él.
* `estilos/dominante_subdominante.qml` conserva la simbología original como respaldo.
