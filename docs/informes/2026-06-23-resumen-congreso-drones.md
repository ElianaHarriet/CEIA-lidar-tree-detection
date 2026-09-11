# De la nube de puntos al árbol individual: pipeline automatizado para inventario forestal con LiDAR drone

> **Documento archivado - resumen preliminar de junio de 2026 para el International Drone Congress 2026. Conservado por historial, no se actualiza.**
>
> **Aviso sobre métricas históricas:** los valores de este resumen son preliminares de junio y han sido superados por el consolidado de septiembre de 2026 (`forest_lidar_pipeline/data/06_reporting/consolidated_report/consolidated_report.json`, n=38 a 7,0 m, 2442 árboles). El área de vuelo, el peso del archivo y el conteo de variables citados aquí conservan el valor original por fidelidad histórica; para el estado vigente ver `docs/resultados.md` y `consolidated_report.md`.

**Resumen para el International Drone Congress 2026**

**Autora:** Ing. Eliana Harriet (FIUBA)
**Director:** Ing. Martín Galarza (INTA EEA Yuto, Jujuy)

---

## 1. El problema

El Instituto Nacional de Tecnología Agropecuaria (INTA) releva bosque nativo de las Yungas (Jujuy) utilizando drones con sensor LiDAR. Cada vuelo genera nubes de puntos de cientos de millones de puntos y varios gigabytes. Hasta ahora, extraer información útil de esos datos, como la cantidad de árboles, su ubicación, altura y tamaño de copa, requiere procesamiento manual o herramientas comerciales cerradas, lo que limita la frecuencia y la escala de los inventarios forestales.

Este proyecto, desarrollado como trabajo final de la Especialización en Inteligencia Artificial (FIUBA) en colaboración con INTA, propone un pipeline automatizado y reproducible que transforma la nube de puntos LiDAR cruda en un inventario georreferenciado de árboles individuales.

**Datos de referencia del sitio de trabajo:**
- Vuelo LiDAR aerotransportado sobre bosque nativo de Yungas (Jujuy), ~55 ha [nota histórica: valor preliminar de junio; el consolidado de septiembre es ~40,5 ha según EDA espacial; se conserva ~55 ha por fidelidad histórica]
- Archivo único de ~4,5 GB [nota histórica: valor preliminar; el consolidado es ~4,2 GB], ~131 millones de puntos; ya venía clasificado por el software de adquisición (cada punto etiquetado como suelo, vegetación o ruido)
- 47 copas de árboles medidas a campo (Copa.shp) y 48 puntos georreferenciados con especie (Arboles.shp), provistos por INTA
- Sistema de referencia: EPSG:5346 (POSGAR 2007 / Argentina Zona 4)
- Especies (códigos usados en el relevamiento de campo INTA) presentes en la parcela de validación: SCLO (24 ejemplares), CAPA (14), ASQU (6), ANCO (3), HAIM (1)

---

## 2. Qué hicimos

El procesamiento se organizó en etapas consecutivas, todas ejecutadas de forma automática:

**Limpieza y organización.** La nube original se dividió en 54 teselas de 100 x 100 m para poder procesarla eficientemente. Se eliminaron puntos anómalos (ruido del sensor, aves, reflectancias extremas) y se verificó la correcta alineación espacial entre la nube LiDAR y los polígonos de campo.

**Clasificación suelo / vegetación.** El archivo recibido ya incluía una clasificación provista por el equipo de vuelo (suelo, vegetación, ruido). Se auditó esta clasificación, se removieron los puntos clasificados como ruido (~3 millones de puntos) y se generó una versión depurada lista para las etapas siguientes.

**Altura sobre el suelo.** Para poder comparar árboles en distintas zonas del terreno, la altura de cada punto se re-expresó como metros por encima del suelo local (normalización HAG, *Height Above Ground*). Esto elimina el efecto del relieve y permite trabajar con alturas relativas.

**Detección de árboles individuales.** Sobre los datos normalizados se aplicó un algoritmo de segmentación que identifica las cimas de los árboles y delinea sus copas. Los parámetros del algoritmo no se fijaron manualmente: se evaluaron automáticamente 50 combinaciones distintas y se seleccionó la que mejor desempeño mostró contra las copas medidas en campo.

**Corrección de bordes.** Como el procesamiento se hace por teselas, un árbol ubicado en el borde entre dos tiles puede aparecer duplicado. Se identificaron 356 pares de este tipo y se eliminó el duplicado de menor información.

**Extracción de variables por árbol.** Para cada árbol detectado se calcularon 22 variables estructurales en esta versión preliminar de junio [nota: 22 corresponde al conteo preliminar; el esquema vigente de septiembre es 27 estructurales y 84 RGB, total 111 según `consolidated_report.json`; se conserva 22 por fidelidad histórica]: altura, área y volumen de copa, forma, densidad de puntos, percentiles de altura, estadísticos de intensidad del retorno LiDAR, entre otras.

Todas las etapas están orquestadas con DVC (*Data Version Control*), lo que garantiza que el pipeline sea completamente reproducible: cualquier cambio en los datos o parámetros dispara solo las etapas afectadas.

---

## 3. Resultados principales

El pipeline detectó **2442 árboles individuales** en las ~55 ha del vuelo [nota histórica: densidad sobre ~55 ha preliminar; el consolidado vigente reporta 2442 árboles sobre ~40,5 ha], con una densidad promedio de **44 árboles por hectárea**. Las alturas de los árboles detectados van de 5 a 23 m, con un promedio de 13,6 m. El área de copa promedio es de ~254 m².

La validación contra las 47 copas medidas a campo (una muestra acotada, por lo que las métricas deben tomarse como indicativas) arrojó los siguientes valores:

| Métrica | Valor | En lenguaje simple |
|---|---|---|
| **Recall (exhaustividad)** | 85,1 % | De cada 10 árboles que estaban en el terreno, el sistema encontró entre 8 y 9 |
| **Precisión** | 78,4 % | De cada 10 árboles que el sistema marcó, entre 7 y 8 efectivamente estaban ahí |
| **F1 (balance)** | 81,6 % | Medida combinada de las dos anteriores |

El 98,6 % de los puntos clasificados como vegetación fueron asignados exitosamente a algún árbol.

> **Nota histórica:** métricas preliminares de junio de 2026, conservadas por historial. El consolidado vigente de septiembre mantiene recall 85,1 % / precisión 78,4 % / F1 81,6 % para segmentación, pero la clasificación por grupo se evalúa con n=38 a 7,0 m (macro-F1 0,71 en validación cruzada espacial, 0,58 en prueba norte).

**¿Por qué la precisión no es más alta?** La muestra de validación es pequeña (47 árboles). Es probable que varias de las detecciones marcadas como "no coincidentes" sean árboles reales que simplemente no estaban incluidos en el relevamiento de campo, algo esperable en un bosque nativo denso donde no se midieron todos los individuos. Con una muestra de validación más grande estas métricas se volverían más estables y representativas.

---

## 4. Valor para INTA y aplicaciones

Hoy, con el pipeline desarrollado:

- **De un vuelo LiDAR se pasa a un inventario georreferenciado de árboles individuales** mediante un proceso automatizado que no requiere supervisión manual.
- **Cada árbol registra** su ubicación (coordenadas), altura total, área y volumen de copa, forma, densidad de follaje y 22 variables estructurales adicionales [vigente: 27 + 84 RGB = 111].
- **El resultado es un archivo geoespacial abierto** (GeoPackage) que se abre directamente en QGIS u otros SIG, con dos capas: una de puntos (cimas de los árboles) y otra de polígonos (copas estimadas).
- **El pipeline es reproducible** y está documentado. Puede ejecutarse con nuevos vuelos sin necesidad de ajustes manuales.

Esto abre la puerta a:
- Inventarios forestales más frecuentes y a menor costo
- Monitoreo temporal de la estructura del bosque (crecimiento, mortalidad, dinámica de copas)
- Estimación de biomasa y carbono a partir de las variables estructurales extraídas por árbol
- Base para el siguiente paso del proyecto: clasificación automática de especies mediante inteligencia artificial

---

## 5. Colaboración y próximos pasos

Este trabajo se enmarca en la colaboración entre el Laboratorio de Sistemas Embebidos (LSE) de FIUBA y el INTA EEA Yuto, a través del programa de vinculación tecnológica del LSE. El código del pipeline es abierto y está disponible públicamente.

**Próximos pasos planificados:**
- Incorporar una muestra de validación más amplia (se esperan ~600 árboles adicionales etiquetados)
- Desarrollar la clasificación automática de especies a partir de las variables estructurales extraídas y, potencialmente, de los datos RGB del vuelo [incorporado en septiembre: 84 variables RGB, ablación documentada]
- Evaluar la transferencia del pipeline a nuevos sitios de bosque nativo

---

*Junio 2026. Documento preparado como resumen para el International Drone Congress 2026 (Tucumán, Argentina). Los resultados presentados corresponden al estado preliminar de junio de 2026 y han sido superados por el consolidado de septiembre de 2026 (n=38 a 7,0 m, 2442 árboles, `consolidated_report.json`). El pipeline completo, los reportes detallados y las instrucciones de reproducción están disponibles en el repositorio del proyecto. Valores de ~55 ha / ~4,5 GB / 22 variables citados arriba son históricos; los vigentes son ~40,5 ha / ~4,2 GB / 27 estructurales + 84 RGB.*
