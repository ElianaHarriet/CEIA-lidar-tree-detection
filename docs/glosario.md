# Glosario técnico intermedio

> Diccionario de conceptos técnicos y cómo aplica cada uno en este proyecto. Nivel intermedio: supone familiaridad con teledetección y aprendizaje automático, sin requerir leer el código.

## Datos LiDAR

### LiDAR
Medición de distancias por pulsos láser desde un sensor aerotransportado. En este proyecto: vuelo `IA_LIDAR_Data_001.las` (4,5 GB, 131 millones de puntos, EPSG:5346).

### LAS / LAZ
Formatos de nube de puntos; LAZ es la versión comprimida. En este proyecto: entrada en `.las`, intermedios y muestras en `.laz`, un archivo por árbol en `predicted_las/` (2.442 LAZ más `species_mapping.json`).

### Retorno (return)
Cada pulso láser puede generar varios retornos (primer retorno = copa, último = suelo). En este proyecto: `mean_return_number` y `return_penetration_ratio` son features; la penetración distingue copas densas de ralas.

### Intensidad
Amplitud del retorno, depende del material y la humedad. En este proyecto: `intensity_mean`, `intensity_std`, `intensity_cv` son features; `intensity_cv` es la segunda variable SHAP (0,027).

### Tesela (tile)
Subdivisión espacial para procesar la nube por partes. En este proyecto: 54 teselas; el conteo acumulado por teselas con solape (217,3 M) supera los 131 M del LAS crudo por doble conteo de bordes.

### CRS / EPSG:5346
Sistema de referencia de coordenadas. En este proyecto: POSGAR 2007 faja 4 (metros); todo el pipeline y los GeoPackage trabajan en EPSG:5346. Los recortes de `export_subset.py` exigen ese CRS.

### Clase ASPRS
Código estándar por punto (2 = suelo, 7 = ruido, vegetación = resto). En este proyecto: `classify_ground_vegetation.py` conserva la clase 2 como suelo y elimina la 7.

### HAG (Height Above Ground)
Altura de cada punto sobre el suelo local (nube normalizada). En este proyecto: se obtiene restando el DTM; `z_median` 0,0 en 54/54 teselas verifica la normalización.

## Superficies y alturas

### DTM (Digital Terrain Model)
Ráster del terreno desnudo. En este proyecto: resolución 2 m por tesela; 52/54 teselas válidas (2 de borde sin celdas, WARNING documentado).

### DSM (Digital Surface Model)
Ráster de la superficie superior (vegetación incluida). En este proyecto: 54/54 teselas por máximo Z con relleno TIN.

### CHM / nDSM (Canopy Height Model)
Altura de la vegetación: DSM menos DTM. En este proyecto: se construye por máximo HAG por celda (`_build_chm`); es la entrada de la segmentación.

### TIN (Triangulated Irregular Network)
Interpolación con triángulos entre puntos irregulares. En este proyecto: relleno de huecos del DSM.

## Segmentación

### VWF (Variable Window Filter)
Detección de máximos locales con ventana proporcional a la altura local (Popescu y Wynne 2004): evita fragmentar copas altas. En este proyecto: `_detect_tree_tops` con ventana `a + b·h`, cuantizada a múltiplos de 4 píxeles.

### Supresión de ápices (NMS)
Eliminación de picos duplicados cercanos (supresión de no-máximos). En este proyecto: `_suppress_nearby_apices` con `apex_nms_dist: 0.8` m en `params.yaml`.

### Watershed
Crecimiento de regiones desde semilla (los ápices) sobre el CHM invertido. En este proyecto: `skimage.segmentation.watershed` delimita cada copa (`_watershed_crowns`).

### Ápice / copa / treeID
Ápice: punto máximo de un árbol. Copa: polígono de su proyección. treeID: identificador único global. En este proyecto: 2.671 ápices brutos → 2.442 finales tras deduplicar bordes (`border_dedup`, 229 removidos); capas `apices` y `crowns` en `trees.gpkg`.

### hmin
Altura mínima para considerar un máximo como árbol. En este proyecto: filtra arbustos y ruido bajo del CHM.

## Features

### Percentiles de altura (h_p10…h_p95)
Distribución vertical de puntos por árbol. En este proyecto: `h_p95` y `h_mean` entre las variables SHAP principales.

### Volumen de copa
Volumen 3D ocupado por la copa. En este proyecto: `crown_volume_m3`, séptima variable SHAP.

### Densidad 2D / 3D
Puntos por unidad de área o volumen. En este proyecto: `point_density_2d`, `point_density_3d`; diagnostican teselas ralas.

### Saturación media
Componente de color HSV promediada por árbol. En este proyecto: `saturation_mean`, primera variable SHAP (0,029).

### Diccionario de features
Esquema con nombre, unidad y rango por variable. En este proyecto: `features_dictionary.yaml`; 27 estructurales (29 columnas) y 111 con RGB (113 columnas).

## Modelos

### Random Forest
Ensamble de árboles de decisión por voto. En este proyecto: mejor modelo HU7 (0,705 ±0,109) con 275 árboles, profundidad 16 (`train.final_eval.rf_grupo`).

### XGBoost / LightGBM
Potenciación por gradiente sobre árboles (implementaciones eficiente y ligera). En este proyecto: líneas de base comparadas; por debajo de RF en este conjunto (0,576 / 0,386 en grupo).

### class_weight
Ponderación de clases para compensar desbalance. En este proyecto: `balanced_subsample` en grupo, `balanced` en especie.

### PointNet++
Red neuronal que opera directo sobre nubes de puntos (conjuntos desordenados). En este proyecto: clasificador MLP `32-64-128-256` sobre 2.048 puntos por árbol; 0,567 en grupo, por debajo del tabular con n=38.

### Dropout / weight_decay / early stopping
Regularización: apagado aleatorio de neuronas, penalización de pesos grandes y freno al dejar de mejorar en validación. En este proyecto: dropout 0,7, `weight_decay` 0,001, paciencia 10; tasa de aprendizaje fija 0,001 sin planificador.

### Optuna
Búsqueda bayesiana de hiperparámetros. En este proyecto: `tune_baselines*` (50 ensayos, etapas congeladas); `tune_pointnet.py` no cableado.

### Ablación
Comparar con y sin un componente para medir su aporte. En este proyecto: estructural (0,724) vs estructural+RGB (0,558): RGB rechazado (−16,63 pp, umbral +2,0).

### SHAP
Atribución del aporte de cada variable a cada predicción. En este proyecto: `TreeExplainer` sobre RF (38×111) más importancia por permutación honesta sobre el hold-out.

## Validación

### Validación cruzada espacial
Pliegues contiguos en el espacio en vez de aleatorios, para no filtrar vecindad. En este proyecto: 3 pliegues contiguos en Y (13/13/12 árboles).

### Hold-out 26/12
Zona norte reservada: 26 entrenan, 12 evalúan. En este proyecto: RF grupo 0,580; es la referencia para decisiones, no el CV.

### macro-F1 / balanced accuracy
macro-F1: promedio no ponderado del F1 por clase (castiga clases raras). En este proyecto: métrica principal HU7 (0,705) y HU8 (0,544).

### Matriz de confusión
Tabla de aciertos y confusiones por clase. En este proyecto: grupo CV `[[14,9],[2,13]]`; hold-out `[[3,5],[0,4]]` (5 dominantes como subdominantes).

### Sobreajuste (train-38)
Entrenar y evaluar sobre los mismos 38 da valores inflados. En este proyecto: 0,972 en grupo; solo referencia, nunca decisión.

### Varianza por semillas
Estabilidad ante distintas semillas aleatorias. En este proyecto: `seed_variance_report.json` (grupo 0,682 ±0,037 con semillas 42/1/7/123); HU7 es limítrofe según semilla.

### Join espacial 7,0 m
Vinculación de etiquetas de campo con ápices por cercanía. En este proyecto: 38/48 vinculadas a 7,0 m (óptimo del barrido 5–15 m); el árbol 48 con geometría nula no es recuperable.

### Taxonomía grupo / especie
Dos niveles: grupo ecológico binario (Dominante/Subdominante) y 5 especies. En este proyecto: el grupo es un proxy operativo (familia 1:1 con especie, sin ganancia); HU7 usa grupo, HU8 especie como borrador.

## Trazabilidad y reproducción

### DVC (stage / lock / outs / params / frozen)
Gestor de pipeline: cada etapa declara comando, dependencias y salidas; el candado fija hashes. En este proyecto: 59 etapas; `frozen` congela ajuste y barridos; `dvc status` limpio salvo aviso de congeladas.

### Semilla 42
Semilla fija para reproducibilidad. En este proyecto: `project.seed`, `train.baselines.random_state`, `spatial_split.random_state`.

### GPU Mendieta vs CPU
Entrenamiento PointNet++ en clúster con GPU; en CPU local genera transitorio. En este proyecto: `unc/deploy_pointnet.sh`; el artefacto canónico es `pointnet_results/` bloqueado, no re-ejecutar `train_pointnet` en CPU.

### GPKG / GeoJSON / Parquet
GeoPackage (vectorial con estilos), GeoJSON (vectorial texto) y Parquet (tabular columnar). En este proyecto: predicciones en los tres; `species_predictions.gpkg` (2.442), `predictions.csv/.parquet`, LAZ por árbol.
