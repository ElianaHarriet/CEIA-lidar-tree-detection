# Glosario técnico intermedio

> Este glosario define los términos con su aception técnica. Si una palabra te resulta nueva o no entendés para qué sirve en el trabajo diario, la [guía de onboarding](onboarding.md) explica 20 de los más comunes con una analogía de la vida real, sin jerga.

## Datos LiDAR

### Clase ASPRS
Código estándar por punto (2 = suelo, 7 = ruido, vegetación = resto). En este proyecto: `classify_ground_vegetation.py` conserva la clase 2 como suelo y elimina la 7.

### CRS / EPSG:5346
Sistema de referencia de coordenadas. En este proyecto: POSGAR 2007 faja 4 (metros); todo el pipeline y los GeoPackage trabajan en EPSG:5346. Los recortes de `export_subset.py` exigen ese CRS.

### Filtrado de ruido (denoise)
Eliminación de puntos atípicos (aves, retornos erráticos) antes de procesar. En este proyecto: etapa `denoise` con PDAL previa a la clasificación; sin este paso el ruido contamina suelo y copas.

### HAG (Height Above Ground)
Altura de cada punto sobre el suelo local (nube normalizada). En este proyecto: se obtiene restando el DTM; `z_median` 0,0 en 54/54 teselas verifica la normalización.

En profundidad: el LiDAR mide alturas absolutas (cota sobre el nivel del mar), pero un árbol de 15 m en una loma y otro de 15 m en un bajo tienen cotas distintas. Sin normalizar, ninguna medida de altura sirve para comparar árboles ni para segmentar. Restar el DTM convierte cada punto en "altura sobre el suelo que pisa", que es la magnitud con significado forestal. Por eso toda la cadena (CHM, features, modelos) cuelga de la calidad del DTM: si el suelo está mal clasificado, todas las alturas arrastran el error. El control es la mediana de puntos de suelo por tesela pegada a 0 m.

### Intensidad
Amplitud del retorno, depende del material y la humedad. En este proyecto: `intensity_mean`, `intensity_std`, `intensity_cv` son features; `intensity_cv` es la segunda variable SHAP (0,027).

### LAS / LAZ
Formatos de nube de puntos; LAZ es la versión comprimida. En este proyecto: entrada en `.las`, intermedios y muestras en `.laz`, un archivo por árbol en `predicted_las/` (2.442 LAZ más `species_mapping.json`).

### LiDAR
Medición de distancias por pulsos láser desde un sensor aerotransportado. En este proyecto: vuelo `IA_LIDAR_Data_001.las` (4,5 GB, 131 millones de puntos, EPSG:5346).

### PDAL
Biblioteca de pipelines de nubes de puntos (filtros encadenables en JSON). En este proyecto: `denoise_data.py` filtra ruido con pipeline PDAL.

### Retorno (return)
Cada pulso láser puede generar varios retornos (primer retorno = copa, último = suelo). En este proyecto: `number_of_returns` cuenta retornos por pulso; `mean_return_number` y `return_penetration_ratio` son features y la penetración distingue copas densas de ralas.

### Tesela (tile)
Subdivisión espacial para procesar la nube por partes. En este proyecto: 54 teselas; el conteo acumulado por teselas con solape (217,3 M) supera los 131 M del LAS crudo por doble conteo de bordes.

## Superficies y alturas

### CHM / nDSM (Canopy Height Model)
Altura de la vegetación: DSM menos DTM. En este proyecto: se construye por máximo HAG por celda (`_build_chm`); es la entrada de la segmentación.

En profundidad: el CHM aplasta la nube 3D a una imagen 2D donde cada píxel vale "altura de lo más alto". Esa simplificación es lo que permite usar visión por computadora clásica (filtros de máximos, watershed) en vez de razonar en 3D. El costo: se pierde la estructura vertical interna (un árbol bajo tapado por otro desaparece del CHM) y la resolución de celda manda (a 2 m, dos ápices a menos de 2 m se fusionan en un píxel). Por eso el CHM de segmentación se construye más fino que el de 2 m de los rásteres de reporte.

### DSM (Digital Surface Model)
Ráster de la superficie superior (vegetación incluida). En este proyecto: 54/54 teselas por máximo Z con relleno TIN.

### DTM (Digital Terrain Model)
Ráster del terreno desnudo. En este proyecto: resolución 2 m por tesela; 52/54 teselas válidas (2 de borde sin celdas, WARNING documentado).

### Efecto de borde
Artefactos por cortar la nube en teselas: copas partidas y puntos contados dos veces. En este proyecto: `clean_border_tiles` y `border_dedup` (2.671 → 2.442) lo corrigen; explica el conteo acumulado de 217,3 M.

En profundidad: partir en teselas es obligatorio (la nube no entra en memoria), pero todo árbol que cae sobre un corte aparece en dos teselas y se segmenta dos veces. Sin corrección, el inventario sobrestima individuos y las coberturas por tesela se inflan. La deduplicación compara pares de candidatos entre teselas vecinas y conserva uno solo, con 356 pares detectados y 229 removidos. Es también la razón de que la cobertura bruta supere el 100 %: antes de deduplicar, las copas de borde se suman dos veces.

### Suavizado gaussiano
Promediado ponderado con campana gaussiana para atenuar ruido sin borrar picos. En este proyecto: `chm_smooth_sigma: 3.0` suaviza el CHM antes de detectar ápices.

### TIN (Triangulated Irregular Network)
Interpolación con triángulos entre puntos irregulares. En este proyecto: relleno de huecos del DSM.

## Segmentación

### Ápice / copa / treeID
Ápice: punto máximo de un árbol. Copa: polígono de su proyección. treeID: identificador único global. En este proyecto: 2.671 ápices brutos → 2.442 finales tras deduplicar bordes (`border_dedup`, 229 removidos); capas `apices` y `crowns` en `trees.gpkg`.

### Área mínima de copa
Umbral que descarta regiones segmentadas demasiado chicas para ser un árbol. En este proyecto: `min_crown_area_m2: 10.0` filtra fragmentos en `_filter_small_crowns`.

### Filtro de máximos (maximum_filter)
Operador que conserva píxeles mayores o iguales que su ventana: detecta picos locales. En este proyecto: es el motor del VWF (`scipy`), aplicado una vez por cada tamaño de ventana cuantizado.

### hmin
Altura mínima para considerar un máximo como árbol. En este proyecto: filtra arbustos y ruido bajo del CHM; `min_veg_height: 2.0` m es el umbral general de vegetación en `params.yaml`.

### Supresión de ápices (NMS)
Eliminación de picos duplicados cercanos (supresión de no-máximos). En este proyecto: `_suppress_nearby_apices` con `apex_nms_dist: 0.8` m en `params.yaml`.

### VWF (Variable Window Filter)
Detección de máximos locales con ventana proporcional a la altura local (Popescu y Wynne 2004): evita fragmentar copas altas. En este proyecto: `_detect_tree_tops` con ventana `a + b·h`, cuantizada a múltiplos de 4 píxeles.

En profundidad: con ventana fija pasa lo peor de los dos mundos: si es chica, una copa grande y rugosa genera varios picos falsos (sobresegmentación); si es grande, dos árboles bajos y juntos se fusionan en uno (subsegmentación). La ventana variable adapta la búsqueda al tamaño esperado del árbol en cada píxel: donde el CHM es alto busca picos separados, donde es bajo admite picos juntos. Los parámetros `a` y `b` se calibraron por barrido y la cuantización a múltiplos de 4 píxeles abarata el cómputo con error acotado a 1,5 m. Aun así, el techo medido del método en este bosque ronda precisión 0,78: la validación de campo siempre hace falta.

### Watershed
Crecimiento de regiones desde semilla (los ápices) sobre el CHM invertido. En este proyecto: `skimage.segmentation.watershed` delimita cada copa (`_watershed_crowns`).

En profundidad: la idea es geográfica, los ápices son nacientes y el algoritmo inunda el relieve invertido hasta que las cuencas se tocan: cada cuenca es una copa. Funciona bien cuando los ápices están bien puestos y mal cuando hay picos falsos (cada pico espurio se vuelve un "árbol"). Por eso watershed nunca va solo: depende del VWF más la supresión de ápices y del filtrado por área mínima. El resultado son etiquetas por píxel que después se transfieren a los puntos 3D (`_assign_points_watershed`), porque la clasificación final necesita la nube completa, no solo el ráster.

## Features

### Cobertura bruta / neta
Bruta: suma de áreas de copas (supera 100 % por superposición). Neta: área de la unión (real). En este proyecto: 112,11 % bruta vs 63,07 % neta; la neta es la referencia operativa.

### Coeficiente de variación (CV)
Desvío sobre media: dispersión relativa. En este proyecto: `h_cv` (rango 0–5) describe copas parejas vs irregulares en altura.

### Densidad 2D / 3D
Puntos por unidad de área o volumen. En este proyecto: `point_density_2d`, `point_density_3d`; diagnostican teselas ralas.

### Diccionario de features
Esquema con nombre, unidad y rango por variable. En este proyecto: `features_dictionary.yaml`; 27 estructurales (29 columnas) y 111 con RGB (113 columnas).

### Elongación / ejes principales (PCA)
Relación entre eje mayor y menor de la proyección de la copa (componentes principales). En este proyecto: `crown_elongation`; copas alargadas vs redondas.

### Envolvente convexa (convex hull)
Polígono convexo mínimo que encierra los puntos: aproxima área y compacidad de copa. En este proyecto: `crown_area_m2` y `crown_solidity` (área sobre envolvente).

### Esbeltez (hw_ratio)
Altura sobre raíz del área de copa: árboles esbeltos vs achaparrados. En este proyecto: `hw_ratio` (rango 0–15), adimensional.

### Especies del sitio (códigos)
Cinco especies de gran porte: SCLO quebracho colorado (*Schinopsis lorentzii*), HAIM lapacho rosado (*Handroanthus impetiginosus*), ASQU quebracho blanco (*Aspidosperma quebracho-blanco*), ANCO cebil (*Anadenanthera colubrina*), CAPA guayacán (*Caesalpinia paraguariensis*). En este proyecto: `config/taxonomy.yaml`; Dominante = HAIM+SCLO, Codominante = resto.

### Excentricidad de copa
Desplazamiento del ápice respecto del centroide, normalizado por el radio. En este proyecto: `crown_eccentricity`; detecta copas inclinadas o segmentación corrida.

### Fracción iluminada (sunlit)
Proporción de puntos de la copa en carasoleada. En este proyecto: `sunlit_fraction`; corrige el sesgo de color entre sol y sombra.

### Índices de vegetación RGB
Combinaciones de bandas que resaltan verdor: GLI, VARI, ExG, ExGR, NDI, TGI, RGBVI más cocientes rg/rb/gb. En este proyecto: `compute_vegetation_indices`; señal espectral sin sensor multiespectral.

### Intensidad corregida
Intensidad compensada por ángulo de escaneo (la reflectancia depende de la dirección). En este proyecto: `intensity_corrected_mean`; evita que la geometría del vuelo sesgue el color.

### Percentiles de altura (h_p10…h_p95)
Distribución vertical de puntos por árbol. En este proyecto: `h_p95` y `h_mean` entre las variables SHAP principales.

### RGB normalizado
Canales divididos por su suma (r+g+b): invariante al brillo. En este proyecto: `r_norm`, `g_norm`, `b_norm`, `brightness`; base de `saturation_mean`, primera variable SHAP (0,029).

### RGB vertical estratificado
Color por mitad superior e inferior de la copa más su gradiente. En este proyecto: `upper_r`, `lower_r`, `gradient_r` (y verde/azul); captura copa iluminada arriba y sombra abajo.

### Saturación media
Componente de color HSV promediada por árbol. En este proyecto: `saturation_mean`, primera variable SHAP (0,029).

### Sesgo y curtosis (skew, kurtosis)
Tercer y cuarto momentos: asimetría y puntiagudez de una distribución. En este proyecto: `h_skew`, `h_kurt` (forma vertical) y `crown_asymmetry` (tercer momento en XY).

### Textura espectral
Variabilidad del color dentro de la copa (sesgo, curtosis y correlaciones entre canales). En este proyecto: `skew_r`, `kurt_r`; copas heterogéneas vs homogéneas.

### Volumen de copa
Volumen 3D ocupado por la copa. En este proyecto: `crown_volume_m3`, séptima variable SHAP.

## Modelos

### Ablación
Comparar con y sin un componente para medir su aporte. En este proyecto: estructural (0,694) vs estructural+RGB (0,679): RGB rechazado (−1,48 pp, umbral +2,0).

En profundidad: la ablación responde si algo "aporta de verdad" o solo decora. Aquí el resultado fue contraintuitivo: agregar 84 variables de color empeoró 16 puntos. Con 38 muestras y 111 variables, el modelo no aprende color, aprende ruido: cada variable extra es una oportunidad más de memorizar los 38 casos. La lección es que "más información" no es "más señal" cuando los datos son pocos. El color queda guardado y versionado para cuando haya más etiquetas, y la decisión de hoy es no usarlo.

### Adam
Optimizador por gradiente con momento adaptativo por parámetro. En este proyecto: entrena PointNet++ con tasa fija 0,001.

### Barrido en grilla (grid search)
Probar combinaciones exhaustivas de hiperparámetros. En este proyecto: `param_sweep_segmentation.py` calibra VWF y watershed (etapa congelada, ejecución manual).

### class_weight
Ponderación de clases para compensar desbalance. En este proyecto: `balanced_subsample` en grupo, `balanced` en especie.

### Dropout / weight_decay / early stopping
Regularización: apagado aleatorio de neuronas, penalización de pesos grandes y freno al dejar de mejorar en validación. En este proyecto: dropout 0,7, `weight_decay` 0,001, paciencia 10; tasa de aprendizaje fija 0,001 sin planificador.

### Hiperparámetros
Ajustes del algoritmo fijados antes de entrenar (no aprendidos). En este proyecto: `n_estimators`, `max_depth`, `min_samples_leaf`, `learning_rate`; los finales viven en `train.final_eval` de `params.yaml`.

### Impureza de Gini
Medida de mezcla de clases que cada división del árbol minimiza. En este proyecto: importancia Gini como referencia rápida, corregida por SHAP (Gini sesga hacia variables continuas).

### Importancia por permutación
Aporte medido desordenando una variable y viendo cuánto cae la métrica. En este proyecto: 50 repeticiones sobre el hold-out como control honesto del SHAP.

### Max-pooling global
Resume cada nube al máximo por dimensión: invariante al orden de puntos. En este proyecto: agrega los MLP por punto en un vector global por árbol.

### MLP compartido
Misma red pequeña aplicada a cada punto por separado. En este proyecto: bloques `_MLPBlock` de PointNet++ con canales `32-64-128-256`.

### Normalización por capas (LayerNorm)
Reescalado de activaciones por capa para estabilizar el entrenamiento. En este proyecto: en cada bloque MLP de PointNet++ junto a ReLU.

### Optuna
Búsqueda bayesiana de hiperparámetros. En este proyecto: `make tune` propone valores para la tabla `train.baselines` (50 ensayos); no es una etapa del pipeline. `tune_pointnet.py` no cableado.

### PointNet++
Red neuronal que opera directo sobre nubes de puntos (conjuntos desordenados). En este proyecto: clasificador MLP `32-64-128-256` sobre 2.048 puntos por árbol; 0,567 en grupo, por debajo del tabular con n=38.

En profundidad: en vez de resumir cada árbol en 27 números hechos a mano, PointNet++ mira los 2.048 puntos crudos y aprende sola qué mirar. Con miles de árboles etiquetados suele ganar; con 38 pierde contra Random Forest (0,567 vs 0,705) porque una red con miles de parámetros y 38 ejemplos memoriza en vez de generalizar. Queda como vía abierta: si INTA junta los 58+ árboles del plan de muestreo, el modelo 3D es el primer candidato a reevaluar. Necesita GPU para entrenar; en CPU solo se ejecuta inferencia.

### Random Forest
Ensamble de árboles de decisión por voto. En este proyecto: mejor modelo HU7 (0,705 ±0,109) con 275 árboles, profundidad 16 (`train.final_eval.rf_grupo`).

### ReLU
Función que deja pasar solo valores positivos (max(0,x)). En este proyecto: activación de cada bloque MLP de PointNet++.

### SHAP
Atribución del aporte de cada variable a cada predicción. En este proyecto: `TreeExplainer` sobre RF (38×111) más importancia por permutación honesta sobre el hold-out.

En profundidad: un modelo que acierta sin explicar por qué no sirve para gestión forestal: nadie marca un árbol para raleo porque "la computadora dice". SHAP reparte el crédito de cada predicción entre variables, y el ranking resultante (`saturation_mean`, `intensity_cv`, `height_m`) dice qué mira el modelo: color de copa, densidad del retorno y altura. Eso permite dos cosas: auditar que el modelo usa señales físicamente razonables (y no artefactos del vuelo) y orientar el próximo muestreo (si la altura manda, medir alturas de campo con más cuidado). La importancia por permutación sobre el hold-out es el control honesto: mide el aporte en datos que el modelo nunca vio.

### Softmax / entropía cruzada
Softmax convierte puntajes en probabilidades; entropía cruzada es la pérdida a minimizar. En este proyecto: salida y pérdida de PointNet++ (`CrossEntropyLoss` con pesos de clase).

### StratifiedKFold
Validación cruzada que preserva la proporción de clases por pliegue. En este proyecto: ablación RGB con 5 pliegues estratificados (no espaciales: solo referencia, no canónica).

### XGBoost / LightGBM
Potenciación por gradiente sobre árboles (implementaciones eficiente y ligera). En este proyecto: líneas de base comparadas; por debajo de RF en este conjunto (0,636 / 0,328 en grupo).

## Validación

### Fuga de datos (leakage)
Información de evaluación filtrada al entrenamiento (ej: elegir variables con todos los datos). En este proyecto: hold-out 26/12 sin fuga entre zonas; el 0,78 con 10 features se descarta por fuga en el ranking.

En profundidad: la fuga es el error más caro porque infla las métricas sin que nada falle visiblemente. El caso de este proyecto es de manual: elegir las 10 mejores variables mirando los 38 árboles y después "evaluar" sobre esos mismos 38 da 0,78, un número que evapora en cuanto el modelo ve bosque nuevo. La defensa tiene dos capas: separación espacial estricta (nada del norte toca el entrenamiento) y la regla de que toda decisión (variables, umbrales, hiperparámetros) se toma solo con datos de entrenamiento. Cada vez que un número parece demasiado bueno, la primera sospecha es fuga.

### Hold-out 26/12
Zona norte reservada: 26 entrenan, 12 evalúan. En este proyecto: RF grupo 0,580; es la referencia para decisiones, no el CV.

En profundidad: la validación cruzada mezcla pliegues de todo el sitio, así que el modelo siempre vio bosque parecido al de prueba. El hold-out norte es otra historia: es una zona completa que el modelo nunca vio, con otra composición (8 dominantes y 4 codominantes). Por eso 0,580 duele más que 0,705 pero vale más: mide lo que pasaría al llevar el modelo a un bosque nuevo. La regla operativa es directa: ninguna decisión de gestión se toma con el CV; se toma con el hold-out.

### Join espacial 7,0 m
Vinculación de etiquetas de campo con ápices por cercanía. En este proyecto: 38/48 vinculadas a 7,0 m (óptimo del barrido 5–15 m); el árbol 48 con geometría nula no es recuperable.

En profundidad: el GPS de campo y el ápice LiDAR del mismo árbol casi nunca coinciden exacto: hay error de GPS, la copa se desplaza del tronco y el ápice detectado puede correrse. El join une cada etiqueta con el ápice más cercano dentro de un radio, y el radio se eligió por barrido: a 5 m se pierden árboles reales (34 vinculados), a 15 m aparecen colisiones (un ápice reclamado por dos etiquetas). 7,0 m maximiza vinculados (38) con una sola ambigüedad. Es el cuello de botella silencioso del proyecto: de 120 árboles de campo solo 38 llegan al modelo, y cada metro de tolerancia de más o de menos cambia el conjunto de entrenamiento.

### macro-F1 / balanced accuracy
macro-F1: promedio no ponderado del F1 por clase (castiga clases raras). En este proyecto: métrica principal HU7 (0,705) y HU8 (0,544).

En profundidad: la exactitud global (accuracy) miente con clases desbalanceadas: un modelo que dice "todo es codominante" acierta el 60 % sin saber nada. macro-F1 promedia el desempeño por clase con igual peso, así que una clase rara mal clasificada hunde el número aunque sean pocos casos. Por eso es la métrica del Charter y por eso HU8 da 0,544 aunque SCLO llegue a 0,86: HAIM y ANCO en cero arrastran el promedio. Leer macro-F1 es leer al peor alumno, no al promedio del curso.

### Matriz de confusión
Tabla de aciertos y confusiones por clase. En este proyecto: grupo CV `[[14,9],[2,13]]`; hold-out `[[3,5],[0,4]]` (5 dominantes como codominantes).

### Precisión / exhaustividad (recall)
Precisión: de lo predicho como clase X, cuánto acierta. Exhaustividad: de la clase X real, cuánto recupera. El F1 las combina (F-beta las pondera). En este proyecto: hold-out grupo con precisión 1,00/0,44 y exhaustividad 0,375/1,00 (dominante/codominante).

### Sobreajuste (train-38)
Entrenar y evaluar sobre los mismos 38 da valores inflados. En este proyecto: 0,972 en grupo; solo referencia, nunca decisión.

En profundidad: con 111 variables y 38 muestras, memorizar es más fácil que aprender: el modelo puede guardar cada árbol casi individualmente y "acertar" 0,972 sin haber entendido nada del bosque. Ese número no predice el futuro, describe el pasado. Sirve para una sola cosa: verificar que el pipeline funciona (si ni memorizando acierta, hay un bug). La generalización real la miden el CV espacial y el hold-out, siempre más bajos y siempre más honestos.

### Taxonomía grupo / especie
Dos niveles: grupo ecológico binario (Dominante/Codominante) y 5 especies. En este proyecto: el grupo es un proxy operativo (cuatro familias para cinco especies, sin ganancia); HU7 usa grupo, HU8 especie como borrador.

En profundidad: el Charter pedía clasificar por familia (hasta 6 categorías), pero en este bosque casi todas las familias tienen una sola especie muestreada, con Fabaceae como única excepción: predecir familia o especie es casi el mismo problema. La salida fue agrupar por rol ecológico (emergentes del dosel vs dosel general), que además de dar un problema binario aprendible con 38 casos, responde una pregunta de gestión directa: dónde están los grandes. El costo es honestidad taxonómica: el modelo no distingue quebracho colorado de lapacho, y eso debe quedar claro antes de usarlo en un inventario oficial.

### Spatial cross-validation
Pliegues contiguos en el espacio en vez de aleatorios, para no filtrar vecindad. En este proyecto: 3 pliegues contiguos en Y (13/13/12 árboles).

En profundidad: con validación cruzada común, un árbol de prueba puede estar a 5 metros de uno de entrenamiento: misma loma, mismo suelo, casi el mismo bosque. El modelo "acierta" porque reconoce el lugar, no la especie. Los pliegues contiguos obligan a generalizar a otra zona del sitio, y la dispersión entre pliegues (0,690 / 0,845 / 0,580) ya avisa que el norte es distinto del resto. Esa varianza entre pliegues es información, no ruido: anticipa cuánto puede caer el modelo en bosque nuevo.

> **No confundir con "validación espacial".** Son dos cosas distintas y el español las separa: la *spatial cross-validation* es el esquema de partición de los datos para evaluar el modelo, y "validación espacial" es comprobar que un resultado geográfico sea correcto contra una referencia. Así se usa en `04_segmentation/metodologia.md`, al cruzar los ápices detectados contra `Arboles.shp`, y en `01_ingestion/metodologia.md`, al corregir el CRS antes de validar. Las dos se escriben en español a propósito: no son calcos.

### Spatial split
La partición del sitio en franjas geográficas que define los pliegues. En este proyecto: tres franjas contiguas en el eje Y, generadas por `steps/08_model/spatial_split.py` y repartidas con `assign_fold`.

Es lo que produce la spatial cross-validation: el corte es geográfico y no aleatorio, y por eso las franjas quedan desbalanceadas por dirección (la franja norte tiene 0,58 de *macro-F1*). La diferencia importa al comparar contra HU6, que usa `StratifiedKFold` aleatorio y por eso no suffers fuga espacial.

### Early stopping
Corte del entrenamiento cuando la métrica de validación deja de mejorar durante un número fijo de épocas (la *paciencia*). En este proyecto: `EarlyStopping` en `steps/09_pointnet/utils.py`, con paciencia de diez épocas sobre *macro-F1*.

Es el mecanismo de regularización principal del PointNet++, más que el *dropout*: con 38 árboles no hay datos para sostener otras penalizaciones. Se combina con la tasa de aprendizaje fija de 0,001, sin *scheduler*.

### Scheduler
Ajuste automático de la tasa de aprendizaje durante el entrenamiento. En este proyecto: **no se usa**, decisión deliberada y documentada.

Un *scheduler* como `ReduceLROnPlateau` necesita varias épocas sin mejora para activarse, y con ~25 árboles por franja de entrenamiento la paciencia de diez épocas del *early stopping* se activa antes de que el *scheduler* tenga efecto. Se preferió una tasa fija, con menos hiperparámetros que optimizar y menos superficie de sobreajuste.

### Checkpoint
Copia del modelo entrenado en un momento dado, para poder seguir o inferir sin retrainar. En este proyecto: un `fold_{id}_best.pt` por franja, más un `pointnet_results/metrics.json` por corrida.

Cuando `train.gpu_available` está en `false` y **no existe ningún resultado previo**, el pipeline escribe un marcador de posición en `metrics.json` (`mean_macro_f1: 0.0`, sin checkpoint): deja las etapas siguientes reproducibles en CPU, pero no es un modelo entrenado. Si ya hay un resultado real, se conserva sin tocarse. Los *checkpoints* de cinco clases de julio de 2026 no son compatibles con el modelo final de dos clases y requieren reentrenamiento.

### Weight decay
Penalización L2 sobre los pesos, que penaliza los valores grandes y reduce el sobreajuste. En este proyecto: `weight_decay` = 0,001 en `params.yaml`.

Se suma al *dropout* de 0,7 en el clasificador. La normalización por capas interactúa con L2 de forma distinta a la red de Radford, así que su efecto real acá es modesto y no se aisló.

### Dropout
Apagado aleatorio de neuronas durante el entrenamiento, como regularización. En este proyecto: 0,7 en el clasificador, configurable en `params.yaml`.

Con 38 árboles etiquetados el modelo memoriza rápido; el *dropout* alto es la respuesta. En inferencia todas las neuronas están activas y se promedian, que es por eso que el *early stopping* sigue siendo necesario: el *dropout* no evita que el entrenamiento se pase de largo.

### Batch size
Cantidad de árboles por paso de optimización. Configurable en `params.yaml` y ajustada por *tune_pointnet.py*.

### Varianza por semillas
Estabilidad ante distintas semillas aleatorias. En este proyecto: `seed_variance_report.json` (grupo 0,682 ±0,037 con semillas 42/1/7/123); HU7 es limítrofe según semilla.

En profundidad: Random Forest tiene azar interno (qué muestras y variables prueba cada árbol). Con miles de datos ese azar se promedia y da igual; con 38, cambiar la semilla mueve el resultado de 0,647 a 0,730. Eso significa que el 0,705 reportado tiene suerte adentro: dos de cuatro semillas caen bajo el umbral 0,70. No invalida el modelo, pero obliga a reportar el rango y no un número puntual. Es la evidencia más directa de que hacen falta más etiquetas.

## Trazabilidad y reproducción

### DVC (stage / lock / outs / params / frozen)
Gestor de pipeline: cada etapa declara comando, dependencias y salidas; el candado fija hashes. En este proyecto: 57 etapas; `frozen` congela las etapas manuales; `dvc status` sale limpio.

### GPKG / GeoJSON / Parquet
GeoPackage (vectorial con estilos), GeoJSON (vectorial texto) y Parquet (tabular columnar). En este proyecto: predicciones en los tres; `species_predictions.gpkg` (2.442), `predictions.csv/.parquet`, LAZ por árbol.

### GPU Mendieta vs CPU
Entrenamiento PointNet++ en clúster con GPU; en CPU local genera transitorio. En este proyecto: `unc/deploy_pointnet.sh`; el artefacto canónico es `pointnet_results/` bloqueado, no re-ejecutar `train_pointnet` en CPU.

### Semilla 42
Semilla fija para reproducibilidad. En este proyecto: `project.seed`, `train.baselines.random_state`, `spatial_split.random_state`.
