# Entregables

> Archivos listos en `forest_lidar_pipeline/data/06_reporting/` con sistema EPSG:5346 y 2442 árboles para el monitoreo de 200 a 300 hectáreas. Esta página explica qué contiene cada archivo, cómo abrirlo y cómo reproducirlo.

Esta guía está pensada para que el equipo pueda usar los resultados sin depender del equipo original y para que pueda cederlos a terceros con la documentación necesaria.

## Archivos incluidos

| Archivo | Tamaño aproximado | Contenido | Apertura recomendada |
|---|---|---|---|
| `species_predictions.gpkg` | 492 kilobytes con 2442 filas | Grupo ecológico por árbol con probabilidad por clase y geometría del ápice. HU7 con dominante y subdominante. | QGIS |
| `species_predictions_especie.gpkg` | 492 kilobytes con 2442 filas | Misma estructura para HU8 con cinco especies como borrador. | QGIS |
| `predicted_las/` | 2.443 archivos (2.442 LAZ, uno por árbol, más `species_mapping.json`) con 1,6 gigabytes en total | Un archivo por árbol con puntos etiquetados por identificador. Cada archivo conserva la altura sobre el suelo y el color. | CloudCompare con `laspy` |
| `predicted_las_especie/` | 2.443 archivos (2.442 LAZ más `species_mapping.json`) | Variante por especie. | Idem |
| `trees.gpkg` | 1,7 megabytes | Detección sin especie con capas de ápices y copas. | QGIS |
| `consolidated_report.json` con `20` kilobytes y `consolidated_report.md` con `4,7` kilobytes y cuatro imágenes de matrices | - | Resumen con validación cruzada `0,705`, prueba en zona desconocida `0,580`, precisión y exhaustividad por clase y entrenamiento con `38` en `0,972`. | Visor de texto o navegador |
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

La herramienta `export_predicted_las` genera un LAZ por árbol (2.442 archivos, con identificadores no contiguos entre 3 y 2.443) más `species_mapping.json`. Cada archivo conserva los puntos con los campos de identificador de árbol, altura sobre el suelo y color. Resulta útil para auditar copas entre `15` y `20` metros, que concentran el `62` por ciento de los errores.

## Schema de predicciones con ejemplos

El producto final de HU7 es una categoría por árbol en una tabla: `species_predictions/predictions.csv` con columnas `treeID`, `predicted_species`, `prob_Dominante` y `prob_Subdominante` (2.442 filas). Ejemplo real:

```text
treeID,predicted_species,prob_Dominante,prob_Subdominante
3,Subdominante,0.14,0.86
4,Subdominante,0.15,0.79
6,Dominante,0.50,0.50
7,Subdominante,0.23,0.77
8,Subdominante,0.27,0.73
```

Se genera con:

```bash
uv run python steps/08_model/predict_species.py --feature-path data/04_features/tree_features_with_rgb.parquet --model-dir data/06_reporting/baseline_results_grupo --output-dir data/06_reporting/species_predictions
```

HU8 replica la estructura con cinco especies como borrador (`species_predictions_especie/predictions.csv` con `treeID`, `predicted_species`, `prob_ANCO`, `prob_ASQU`, `prob_CAPA`, `prob_HAIM` y `prob_SCLO`):

```text
treeID,predicted_species,prob_ANCO,prob_ASQU,prob_CAPA,prob_HAIM,prob_SCLO
3,ASQU,0.24,0.28,0.25,0.11,0.12
4,ASQU,0.23,0.28,0.26,0.11,0.12
6,ANCO,0.26,0.25,0.17,0.09,0.23
7,ASQU,0.25,0.32,0.20,0.08,0.15
8,ASQU,0.23,0.25,0.24,0.13,0.14
```

## Productos visuales

Existen: render del CHM (`docs/assets/chm_yuto.png` y ejemplo con copas `docs/assets/render_ejemplo_chm_copas.png`), proyecto QGIS `herramientas/qgis/INTA_Bosque_Yuto.qgs` con las 5 capas estilizadas (predicciones, ápices, teselas, copas y una orthoimage RGB de fondo), matrices de confusión, mapa de errores y gráficos SHAP en `docs/assets/`. No hay ortomosaico fotogramétrico: el pipeline no lo genera. Como fondo del mapa se usa una pseudo-orthoimage construida con `herramientas/scripts/build_orthophoto.py` a partir del RGB de la nube de puntos (gana el punto de mayor Z por celda de 1 m); no corrige geometría de cámara y deja como transparentes las celdas sin retorno. La herramienta `herramientas/scripts/render_productos.py` regenera estos visuales desde los resultados (`--tile`, `--level grupo` o `--level especie`, `--products chm_map dsm_hillshade`, `--list-tiles`).

```bash
uv run python steps/08_model/export_predicted_las.py --tile-dir data/04_features/segmented_tiles_dedup --predictions-path data/06_reporting/species_predictions/predictions.csv --output-dir data/06_reporting/predicted_las
```

## Resumen del sitio y características por árbol

* `site_summary_table.csv` con densidad de `44,14` individuos por hectárea y cobertura neta de `63,07` por ciento en el sitio `IA_LIDAR_Data_001` (55,32 ha).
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

La carpeta `herramientas/` reúne 7 scripts de línea de comandos y el proyecto
QGIS, que trabajan sobre los resultados del pipeline (primero correr el
pipeline). El detalle completo de cada script — con su comando de uso, las
dependencias y cómo regenerar el mapa — está en la
[página de herramientas](herramientas), que se genera desde el
README de la carpeta `herramientas/`, para que las dos copias no se desincronicen.

Para llegar rápido: `INTA_Bosque_Yuto.qgs` en QGIS 3.44+ para ver el mapa
(5 capas), y `inspect_tree.py --tree-id 3` para consultar un árbol puntual.

Si es tu primera vez con la herramienta, la [guía de onboarding](onboarding.md)
te lleva desde cero: qué abrir, cómo leer un árbol y cómo preparar el
material para campo.

## Cesión a terceros

Los resultados se ceden en un zip autocontenido que se arma con un comando:

```bash
uv run python herramientas/scripts/empaquetar_entregables.py
# entregables_INTA_Yuto.zip  (4,1 MB, 18 archivos)
```

El zip reproduce la estructura de carpetas del repositorio, porque el proyecto QGIS busca sus capas por ruta relativa: al descomprimirlo y abrir `herramientas/qgis/INTA_Bosque_Yuto.qgs`, las cinco capas resuelven sin tocar nada. Incluye un `LEEME.txt` con las instrucciones para quien no es técnico y un inventario de los archivos con su tamaño.

La versión por especie, que es un borrador, queda afuera por defecto. Si hace falta, se agrega con `--include-especie`, y el LEEME avisa que no es confiable.

```bash
uv run python herramientas/scripts/empaquetar_entregables.py --include-especie --overwrite
```

La propiedad de los datos corresponde a la institución y la publicación requiere permiso previo, con licencia `CC BY` cuando corresponda. Los datos crudos y la totalidad de los resultados no se incluyen en el paquete: se distribuyen por otro canal.

Ver la página de [Operación](operacion.md) para el flujo con `dvc repro`.

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
