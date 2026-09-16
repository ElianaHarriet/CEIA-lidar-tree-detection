# QGIS — Bosque Yuto

Abrir `INTA_Bosque_Yuto.qgz` en QGIS 3.28 o superior. El proyecto ya tiene 5 capas estilizadas con `estilos/*.qml`.

## Capas

* `trees.gpkg` apices y crowns con 2442 árboles
* `species_predictions.gpkg` con Dominante 1062 y Subdominante 1380 y prob_Dominante
* `site_summary_tiles.geojson` con 54 teselas con densidad 34 a 91 y cobertura

## Estilos

* `estilos/dominante_subdominante.qml` verde para Dominante y naranja para Subdominante con transparencia por prob_Dominante 0,5 a 0,7 semitransparente y >0,7 opaco
* `estilos/densidad.qml` rampa verde claro a oscuro para densidad
