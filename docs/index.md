
# Detección y clasificación de árboles en bosque nativo con LiDAR e inteligencia artificial

> **Wiki del pipeline desarrollado en el marco del Trabajo Final de la Carrera de Especialización en Inteligencia Artificial (FIUBA), con colaboración del Laboratorio de Sistemas Embebidos y la Estación Experimental INTA Yuto.** Escrita en septiembre de 2026, con los resultados de la primera versión del proyecto. Esta versión constituye una base que podrá ampliarse con mejoras futuras.

![Mapa de altura del bosque de Yuto con copas detectadas](assets/chm_yuto.png)
*Mapa de altura del bosque. Los colores van de violeta, que corresponde al suelo, a amarillo, que corresponde a los árboles más altos. Las cruces indican la posición de cada árbol detectado. Fuente: modelo de altura de copas generado a partir del vuelo LiDAR.*

## Sobre esta wiki

Esta wiki está pensada para que cualquier persona del equipo pueda entender el proyecto, reproducir los resultados y adaptar el pipeline sin depender del equipo original. No es necesario tener formación en inteligencia artificial para seguir la guía. Cada página explica los conceptos con lenguaje accesible y deriva los detalles técnicos a la bitácora.

El código canónico está en `forest_lidar_pipeline/`. Esa carpeta concentra el pipeline completo y es la única que se necesita para reproducir el flujo de punta a punta.

**Cómo recorrer la wiki:**

* Si es la primera visita, empezar por esta página y luego por la [guía rápida](quickstart.md).
* Si tenés **Windows y una terminal `cmd.exe` sin nada instalado**, seguí [Windows desde cero](windows.md): la misma receta de la guía rápida, escrita para el Símbolo del sistema.
* Si es tu **primer día usando la herramienta** y venís sin conocimientos técnicos, seguí el [onboarding](onboarding.md): son 8 etapas, de la más básica a la operativa.
* Para entender el flujo técnico, ver [pipeline en siete etapas](pipeline.md).
* Para ajustar parámetros, ver [configuración](config.md).
* Para interpretar los resultados sin entrar en detalles estadísticos, ver [resultados](resultados.md).

## Introducción al proyecto

### Contexto y motivación

La conservación y el manejo sostenible de los bosques nativos son estrategias centrales en la mitigación del cambio climático y en la provisión de servicios ecosistémicos. Para que las inversiones en el mercado de carbono y las políticas de conservación sean efectivas, es necesario contar con estimaciones precisas sobre la composición, la estructura y la dinámica de estos ecosistemas.

En ese marco, la tecnología LiDAR, que corresponde a *Light Detection and Ranging*, y la fotogrametría con dron, que corresponde a *vehículo aéreo no tripulado (VANT)*, permiten obtener modelos tridimensionales con alta resolución espacial. Estas técnicas facilitan la estimación de variables a nivel de árbol individual, como la altura, el volumen y la cobertura de copa. Desde 2021, el equipo técnico de la Estación Experimental INTA Yuto trabaja con imágenes RGB capturadas con dron y, más recientemente, con sensores LiDAR en bosques de las provincias de Salta y Jujuy. Los datos obtenidos representan la información mediante nubes de puntos, cuyo tamaño puede alcanzar varios gigabytes por la alta densidad de puntos.

### Problema y oportunidad

Con herramientas comerciales como los paquetes LiDAR y CloudStation de Yellowscan, ya es posible clasificar suelo y cobertura, generar modelos de elevación y segmentar árboles individuales. Sin embargo, la clasificación precisa de especies a nivel de árbol individual sigue siendo una tarea manual, laboriosa y costosa, lo que limita la frecuencia y la escala de los inventarios.

Frente al volumen de datos disponible, que en este caso abarca un vuelo de 131 millones de puntos, existe una oportunidad para aplicar inteligencia artificial y automatizar la segmentación y la clasificación de especies de forma escalable y reproducible.

## Objetivos

El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos de gran extensión, a partir de nubes de puntos LiDAR y datos de campo.

Los objetivos específicos son:

* construir un flujo de trabajo modular, reproducible y escalable que integre datos LiDAR, imágenes RGB y etiquetas de campo;
* segmentar árboles individuales con alta precisión en la nube de puntos;
* calcular variables estructurales por árbol, como altura, volumen y cobertura de copa;
* clasificar cada árbol a nivel de familia botánica y, cuando los datos lo permitan, a nivel de especie;
* generar entregables listos para su uso en investigación y monitoreo forestal, con reportes de desempeño y documentación para la reproducibilidad.

## Alcance

El proyecto se concentra en un caso de estudio de 200 a 300 hectáreas en bosque nativo del noroeste argentino, con un conjunto de 120 árboles georreferenciados en campo como referencia inicial. De ese conjunto, 38 árboles pudieron vincularse de forma confiable con la nube LiDAR para el entrenamiento y la validación de los modelos. El alcance se limita a árboles de gran porte organizados en hasta seis categorías. El sitio procesado en esta primera versión (`IA_LIDAR_Data_001`) cubre 55,32 hectáreas con 2.442 árboles segmentados (44,14 ind/ha); las 200 a 300 hectáreas corresponden a la campaña completa disponible.

El contexto es la gestión de bosque nativo del INTA: el sitio de estudio está en Yungas (Salta/Jujuy) y la línea afín es el manejo de bosque con ganadería integrada (MBGI) del Chaco Semiárido, destino natural de una futura transferencia de este pipeline.

El pipeline incluye desde la carga y validación de los datos hasta la generación de predicciones por árbol y de los reportes de desempeño. Quedan fuera del alcance de esta primera versión: la adquisición de nuevos vuelos, la recolección de nuevas etiquetas en campo, el desarrollo de una interfaz gráfica y el despliegue en infraestructura de producción. Esas instancias se abordan mediante la documentación técnica que permite al equipo desplegar la solución cuando lo considere oportuno.

## Qué hace el pipeline

El pipeline toma la nube de puntos y la transforma, en siete etapas, en un mapa con la ubicación y la copa de cada árbol. Parte de un vuelo de 131 millones de puntos (217,3 acumulados al procesar por teselas con solape) y genera 2442 árboles individuales con sus medidas.

| Etapa | Qué genera | Dónde se explica |
|---|---|---|
| 01 Ingestión | Nube validada y dividida en teselas | [01 Ingestión](01_ingestion/metodologia.md) |
| 02 Clasificación | Puntos de suelo y vegetación separados | [02 Clasificación](02_classification/metodologia.md) |
| 03 Preprocesamiento | Alturas sobre el suelo | [03 Preprocesamiento](03_preprocessing/metodologia.md) |
| 04 Segmentación | Mapa de árboles individuales | [04 Segmentación](04_segmentation/metodologia.md) |
| 05 Rasterización | Modelos del terreno y de la superficie | [05 Rasterización](05_rasterization/metodologia.md) |
| 06 Resumen | Tabla por sitio con densidad y cobertura | [06 Site summary](06_site_summary/site_summary.md) |
| 07 Características | Tabla con medidas por árbol | [07 Features](07_features/metodologia.md) |
| 08 Modelado | Clasificación por grupo ecológico con Random Forest 0,705 ±0,109 | [08 Modelado](08_model/metodologia.md) |
| 09 PointNet | Clasificación tridimensional con PointNet++ | [09 PointNet](09_pointnet/metodologia.md) |

## Dónde está cada cosa

| Ruta | Contenido | Nota |
|---|---|---|
| `forest_lidar_pipeline/data/` | Resultados finales y reportes | Ruta canónica para `dvc repro` |
| `data/` en la raíz y `lab/` | Exploración previa | Se conservan por historial |
| `docs/` | Esta wiki | Documentación navegable con búsqueda |
| `herramientas/` | Herramientas listas para usar | Ver siguiente sección |
| `taller/`, `gestion_de_proyectos/` y `unc/` | Complementos | Memoria de tesis, planificación y soporte de cómputo |

## Herramientas para aprovechar los resultados

La carpeta `herramientas/` reúne 7 scripts de línea de comandos y el proyecto
QGIS, que trabajan sobre los resultados del pipeline (primero correr el
pipeline). La [página de herramientas](herramientas) tiene el detalle de cada
script y cómo regenerar el mapa; esa página se genera desde
`herramientas/README.md`, así que las dos copias no pueden desincronizarse.

| Carpeta | Para quién | Qué incluye |
|---|---|---|
| `herramientas/qgis/` | No técnico | Proyecto QGIS (`INTA_Bosque_Yuto.qgs`, QGIS 3.44+) con 5 capas: predicciones, ápices, 54 teselas, copas del relevamiento aéreo y orthoimage RGB de fondo. |
| `herramientas/scripts/` | Técnico | 8 CLI con el venv del proyecto, más `make_qgis_project.py` que regenera el proyecto QGIS (necesita PyQGIS). |

## Resultados principales en lenguaje accesible

El sistema clasifica cada árbol en dos grupos ecológicos definidos por su especie y por su posición en el bosque. El grupo dominante agrupa quebracho colorado y lapacho, que emergen del dosel superior. El grupo codominante agrupa las tres especies restantes, que ocupan estratos más bajos.

Con los 38 árboles etiquetados disponibles, el modelo principal acierta en siete de cada diez casos cuando se evalúa con spatial cross-validation y en seis de cada diez cuando se evalúa en una zona desconocida para el modelo, apartada exclusivamente para prueba al norte del predio. El primer número se apoya en 38 árboles repartidos en tres folds; el segundo sale de solo 12, donde un árbol equivocado mueve el resultado ocho puntos y el margen de error es amplio. Conviene leer el segundo como indicativo —el modelo generaliza a una zona no vista, que es lo que se quería comprobar— y no como una medición firme. La clasificación que intenta distinguir las cinco especies por separado aún necesita más ejemplos con mejor balance entre especies; se estima un mínimo de 58 árboles bien distribuidos para alcanzar un desempeño estable. El detalle completo se presenta en la página de [resultados](resultados.md).

Hay una limitación conocida que conviene tener presente al leer estas cifras. El inventario de campo registra 48 árboles, pero la evaluación solo alcanza a 38, porque los diez restantes son los más bajos y finos del predio y el paso que separa un árbol del otro no logra aislarlos. Esa limitación tiene una dirección conocida: los árboles que quedan afuera son los más difíciles, de modo que el desempeño reportado es una cota favorable y no una medición representativa del predio completo. No se corrige en esta versión por falta de información de campo. La [página de resultados](resultados.md#por-qué-la-segmentación-deja-afuera-a-los-árboles-pequeños) explica qué umbrales provocan el efecto y qué haría falta para dimensionarlo.

## Cómo seguir

1. Leer el [onboarding](onboarding.md) si es tu primer día con la herramienta y no venís de la parte técnica.
2. Leer la [guía rápida](quickstart.md) para instalar y ejecutar el pipeline paso a paso.
3. Revisar el [pipeline en siete etapas](pipeline.md) para comprender el flujo completo.
4. Consultar los [entregables](entregables.md) para ver los archivos listos para abrir en QGIS.

*Nota de versión: esta wiki documenta la primera versión del pipeline. El diseño modular permite incorporar mejoras, como nuevas especies, más datos de campo o modelos adicionales, sin reescribir el flujo principal.*

```{toctree}
:maxdepth: 2
:caption: Contenido
:hidden:

onboarding
quickstart
windows
pipeline
config
resultados
entregables
herramientas
operacion
gobernanza
cierre
recomendaciones
glosario
```

```{toctree}
:maxdepth: 1
:caption: Bitácora técnica
:hidden:

README
00_contexto/metodologia
00_contexto/design_decisions
00_contexto/development_timeline
00_contexto/interesados
01_ingestion/metodologia
01_ingestion/datos_reales
02_classification/metodologia
03_preprocessing/metodologia
04_segmentation/metodologia
05_rasterization/metodologia
06_site_summary/site_summary
07_features/metodologia
08_model/metodologia
08_model/analisis_HU7_HU8
08_model/evaluacion_discusion
08_model/HU8_factibilidad
09_pointnet/metodologia
09_pointnet/infra_unc
12_gobernanza/etica
reporting/outputs_reference
informes/factibilidad_HU7_HU8
informes/resultados_HU7_grupo
informes/resultados_HU8_especie
archivo/2026-05-22-informe-avance-01
archivo/2026-06-23-resumen-congreso-drones
misc/figures_index
misc/thesis_structure
```
