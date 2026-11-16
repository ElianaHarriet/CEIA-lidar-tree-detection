# Entregables del pipeline LiDAR — Bosque de Yuto

Este paquete tiene todo lo necesario para **abrir el mapa de los árboles
detectados y clasificados** en QGIS, sin instalar nada del proyecto y sin
tener que correr el pipeline.

## Qué hay adentro

| Archivo | Qué es |
|---|---|
| `herramientas/qgis/INTA_Bosque_Yuto.qgs` | El proyecto de QGIS. Es el mapa: se abre con este archivo. |
| `herramientas/qgis/INTA_Bosque_Yuto_ortho.tif` | La imagen del bosque desde el avión, que va de fondo. |
| `forest_lidar_pipeline/data/06_reporting/species_predictions.gpkg` | Los 2.442 árboles con su grupo ecológico, su altura y su confianza. |
| `forest_lidar_pipeline/data/06_reporting/trees.gpkg` | Los mismos árboles, con el ápice y el contorno de la copa. |
| `forest_lidar_pipeline/data/06_reporting/site_summary_tiles.geojson` | Las 54 teselas en que se dividió el vuelo. |
| `forest_lidar_pipeline/data/06_reporting/site_summary_table.csv` | La tabla resumen del sitio: cantidad de árboles, densidad por hectárea, cobertura. |
| `forest_lidar_pipeline/data/06_reporting/consolidated_report/` | El reporte con las métricas del modelo. |
| `forest_lidar_pipeline/data/06_reporting/error_analysis/` | Los 12 árboles de la prueba y el mapa de dónde se equivocó el modelo. |
| `forest_lidar_pipeline/data/06_reporting/shap_grupo/` | Qué variables pesan más en la clasificación. |
| `forest_lidar_pipeline/data/06_reporting/features_dictionary.yaml` | Qué significa cada variable calculada por árbol. |
| `forest_lidar_pipeline/data/02_external/Copa/` | Las 47 copas medidas en el relevamiento aéreo, que sirven de control. |

## Cómo abrir el mapa

1. Descomprimir el zip en una carpeta cualquiera.
2. Abrir QGIS (versión 3.44 o superior; es gratis).
3. Menú **Archivo → Abrir**, y elegir
   `herramientas/qgis/INTA_Bosque_Yuto.qgs`.

**Abrí el `.qgs`, no el `.qgz`.** Los dos son el mismo proyecto, pero el
`.qgz` guarda las rutas de los archivos y deja de encontrar las capas si se
mueve la carpeta.

Si el lienzo sale blanco: clic derecho sobre la capa `species_predictions` y
elegí **Zoom to Layer**.

## Qué se ve

- **Puntos verdes**: árboles del grupo **dominante** (quebracho colorado y
  lapacho, los que sobresalen del dosel).
- **Puntos naranjas**: árboles del grupo **codominante** (quebracho blanco,
  cebil y guayacán, de estrato más bajo).
- **Contornos amarillos**: las copas medidas a mano en el relevamiento aéreo.
  Donde un contorno amarillo tiene un punto de color adentro, el modelo
  encontró el mismo árbol que se midió en el campo.

## Qué mirar antes de usarlo

- El modelo acierta **6 de cada 10** árboles en una zona que nunca vio
  (0,580). En la validación cruzada acierta 7 de cada 10 (0,705).
- El **97 %** que aparece en algunos reportes es el modelo aplicado a los
  mismos 38 árboles con los que se entrenó: mide memoria, no desempeño. No lo
  uses como número de referencia.
- Se evaluaron **38 de los 48** árboles del inventario de campo. Los 10 que
  quedaron afuera son los más bajos y finos, que son los más difíciles. El
  desempeño reportado es una cota favorable.
- El modelo clasifica en **grupo ecológico**, no en familia botánica. Antes de
  usarlo en inventarios oficiales, hay que validar con INTA que el grupo cubre
  las decisiones que se toman.
- Los árboles chicos quedan fuera: la segmentación no los separa del resto.

## Si querés más

La wiki del proyecto tiene la guía completa de uso, con las herramientas de
línea de comandos para filtrar árboles y sacar material de campo:

<https://elianaharriet.github.io/CEIA-lidar-tree-detection/>

Los datos crudos y los resultados completos no se incluyen en este paquete:
son propiedad de la institución y se distribuyen por otro canal.
