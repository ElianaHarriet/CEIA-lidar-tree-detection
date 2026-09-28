# QGIS — Bosque Yuto (sin datos, lee del pipeline)

Abrir `INTA_Bosque_Yuto.qgz` en QGIS 3.28+. Las 3 capas apuntan por ruta relativa a
`forest_lidar_pipeline/data/06_reporting/` (se generan al correr el pipeline, no se copian aquí).

## Capas

* `species_predictions` (Dominante verde / Subdominante naranja, categorizado por `predicted_species`, estilo incrustado en el proyecto)
* `trees` (ápices, puntos tenues de referencia)
* `tiles` (54 teselas, contorno gris)

## Archivos

* `INTA_Bosque_Yuto.qgs` es el canónico (texto, versionado).
* `INTA_Bosque_Yuto.qgz` es el comprimido que se abre en QGIS. Se regenera desde el `.qgs` cuando cambia el proyecto:

  ```bash
  cd herramientas/qgis
  rm -f INTA_Bosque_Yuto.qgz
  zip -X INTA_Bosque_Yuto.qgz INTA_Bosque_Yuto.qgs
  ```

  QGIS abre un `.qgz` sin metamorphosis. Editar el `.qgz` a mano y olvidar el `.qgs` es la forma habitual de que dejen de coincidir, y por eso un test compara el `.qgs` dentro del `.qgz` con el del repositorio.
* `estilos/dominante_subdominante.qml` es la misma simbología en formato de estilo, para reaplicarla a otra capa o regenerarla. Los colores salen de `herramientas/scripts/_common.py` (`GRUPO_COLORS`) y son los mismos que usa el mapa impreso de `render_productos.py`.
