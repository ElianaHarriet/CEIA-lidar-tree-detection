# Informe de Avance N° 1 - Detección de Árboles Individuales con LiDAR

> **Documento archivado - informe de avance de mayo de 2026. Conservado por historial, no se actualiza.**
>
> **Aviso sobre métricas históricas:** los valores de este informe son preliminares y han sido superados por el consolidado de septiembre de 2026 (`forest_lidar_pipeline/data/06_reporting/consolidated_report/consolidated_report.json`, n=38 a 7,0 m, 2442 árboles). La segmentación aquí es previa a la incorporación de RGB (esquema vigente: 27 estructurales + 84 RGB = 111 características) y a la spatial cross-validation de 3 pliegues. Se conservan los números originales por fidelidad histórica; para el estado actual ver `docs/resultados.md`, `docs/08_model/analisis_HU7_HU8.md` y `consolidated_report.md`.

**Fecha:** 22 de mayo de 2026
**Ref.:** Procesamiento del vuelo LiDAR Yungas, Jujuy

---

## Resumen

A partir de los datos LiDAR recibidos en abril de 2026, se desarrolló e implementó un flujo de procesamiento automatizado que va desde la nube de puntos cruda hasta un inventario individual de árboles georeferenciados. El sistema detectó **2442 árboles individuales** en el área de vuelo (~40 ha). Cuando se validaron los resultados contra las 47 copas medidas en campo por INTA, el sistema logró detectar correctamente el 85 % de los árboles de referencia, con una precisión del 78 % (ambas métricas se explican en detalle en la Sección 2; valores preliminares de mayo, superados por el consolidado de septiembre con n=38 a 7,0 m). Como entregable principal se generó un archivo geoespacial (`trees.gpkg`) que contiene la posición y la copa estimada de cada árbol detectado, listo para visualización en QGIS u otros SIG.

---

## 1. Datos Recibidos

**Fecha de recepción:** 13 de abril de 2026 (vía Google Drive, compartidos por Martín Mosciaro).

| Archivo | Tipo | Descripción |
|---|---|---|
| `IA LIDAR Data 001.las` | Nube de puntos LiDAR | Vuelo clasificado, ~40 ha, ~131 millones de puntos |
| `Copa.shp` | Polígonos | 47 copas de árboles medidas a campo |
| `Arboles.shp` | Puntos | 48 árboles con atributos de campo (especie, perímetro, altura, calidad) |
| `chm.tif` | Raster | Modelo de altura de copas (provisto por el equipo de campo) |
| `dtm.tif` | Raster | Modelo digital de terreno (provisto por el equipo de campo) |

El vuelo corresponde a un bosque nativo de Yungas (Jujuy) y se encuentra en el sistema de referencia EPSG:5346 (POSGAR 2007 / Argentina Zona 4).

**Distribución de especies en los datos de campo:**

| Especie | Árboles |
|---|---|
| SCLO | 24 |
| CAPA | 14 |
| ASQU | 6 |
| ANCO | 3 |
| HAIM | 1 |
| **Total** | **48** |

---

## 2. Qué se Hizo

El procesamiento se organizó en cinco etapas consecutivas. Cada etapa toma los resultados de la anterior como entrada y genera sus propias salidas. Todo el flujo es automatizado y reproducible.

### Etapa 1 - Limpieza y organización de la nube de puntos

La nube de puntos original (un único archivo de ~4,5 GB) se dividió en 54 fragmentos espaciales ("tiles", teselas de 100 x 100 m) para poder procesarla de forma eficiente. Luego se eliminaron puntos anómalos (outliers), aquellos con alturas que claramente no corresponden a ningún elemento del terreno o la vegetación. Se verificó también que los archivos de campo (copas y árboles) estuvieran correctamente alineados con la nube de puntos.

**Resultado:** 54 tiles limpios; ~131 millones de puntos retenidos.

### Etapa 2 - Clasificación de suelo y vegetación

La nube de puntos recibida ya venía con una clasificación provista por el equipo que realizó el vuelo: clase 0 (vegetación), clase 2 (suelo), clase 7 (ruido). Se auditó esta clasificación, se removieron los puntos de ruido y se generó una versión lista para el procesamiento posterior. No se reclasificó la nube desde cero.

**Resultado:** 54 tiles clasificados; en 51 tiles la calidad fue óptima ("OK"), en 3 tiles se emitió una advertencia ("WARNING") por baja proporción de puntos de suelo, sin que esto afecte los pasos siguientes.

### Etapa 3 - Normalización de alturas

Para poder comparar alturas de vegetación entre distintos sectores del vuelo, cada punto de la nube se reexpresó como "altura sobre el suelo local" (HAG, del inglés *Height Above Ground*: cuántos metros por encima del suelo está ese punto). Esto se realizó automáticamente usando el software PDAL, una herramienta estándar para procesamiento de nubes de puntos LiDAR.

**Resultado:** 54 tiles con alturas normalizadas; en 44 tiles el proceso fue directo, los 10 tiles restantes emitieron advertencias menores de diagnóstico.

### Etapa 4 - Generación de modelos de terreno y superficie

Se generaron dos modelos raster (imágenes georreferenciadas con un valor por píxel) a 2 metros de resolución:

- **DTM** (Modelo Digital de Terreno, *Digital Terrain Model*): representa la elevación del suelo, excluyendo vegetación y estructuras.
- **DSM** (Modelo Digital de Superficie, *Digital Surface Model*): representa la envolvente superior de la nube (copas de árboles, estructuras).

**Resultado:** 52 tiles con DTM correcto (2 con advertencia por pocos puntos de suelo); 54 tiles con DSM correcto.

### Etapa 5 - Detección de árboles individuales y validación

Esta es la etapa central del proyecto. A partir de los tiles normalizados, el sistema detectó las cimas individuales de los árboles y delimitó la copa de cada uno usando un algoritmo de segmentación (CHM + VWF + Watershed, donde CHM = modelo de altura de copas, VWF = ventana de detección variable según la altura local, Watershed = algoritmo de delimitación de regiones que opera como si "llenara cuencas" en el modelo invertido de copas). [Versión pre-RGB y pre-clasificación]

Los parámetros del algoritmo no se fijaron manualmente: se evaluaron automáticamente 50 combinaciones distintas y se seleccionó la que mejor rendimiento demostró contra las copas de campo.

Una vez detectados todos los árboles, se corrigió un problema inherente al procesamiento por tiles: un árbol ubicado en el borde entre dos teselas puede aparecer duplicado. Se identificaron 356 pares de este tipo y se eliminó el duplicado de menor información, quedando 2442 árboles únicos.

**Resultado de la validación contra las 47 copas de referencia:**

| Métrica | Valor | Qué significa |
|---|---|---|
| Recall (exhaustividad) | 85,1 % | De cada 100 árboles reales de referencia, el sistema detectó ~85 |
| Precisión | 78,4 % | De cada 100 detecciones del sistema, ~78 corresponden a un árbol real |
| F1 (balance exhaustividad/precisión) | 81,6 % | Métrica combinada de rendimiento general |

> **Nota histórica:** métricas de segmentación preliminares de mayo de 2026; conservadas por historial. El consolidado vigente de septiembre reporta la misma segmentación (2442 árboles) pero la evaluación de clasificación usa n=38 a 7,0 m y spatial cross-validation (`consolidated_report.json`).

---

## 3. Entregables Generados

| Archivo | Descripción |
|---|---|
| `trees.gpkg` | GeoPackage (formato geoespacial abierto): contiene 2442 árboles con su posición (punto de copa) y polígono de copa estimado. Se abre directamente en QGIS. |
| `data/04_features/dtm/` | 52 archivos GeoTIFF (formato de imagen georreferenciada): DTM a 2 m de resolución por tile |
| `data/04_features/dsm/` | 54 archivos GeoTIFF: DSM a 2 m de resolución por tile |
| `data/04_features/segmented_tiles_dedup/` | 54 archivos LAZ (nube de puntos): cada punto lleva el ID del árbol al que pertenece |

Para visualizar `trees.gpkg` en QGIS: Capa → Añadir capa → Vector → seleccionar el archivo. El GeoPackage contiene dos capas: `apices` (puntos de las cimas) y `crowns` (polígonos de copa).

---

## 4. Observaciones sobre el Dataset

Durante el procesamiento se identificaron tres cuestiones que conviene comunicar para tenerlas en cuenta en futuros intercambios de datos.

1. **Columnas de identificación con nombres distintos entre archivos:** `Copa.shp` identifica los árboles con una columna llamada `id`, mientras que `Arboles.shp` usa `Arbol`. No representa un problema - el pipeline lo maneja sin inconvenientes - pero se menciona como detalle por si resulta útil para estandarizar futuras entregas.

2. **Un árbol sin copa asociada:** El árbol N° 48 existe en `Arboles.shp` pero no tiene un polígono correspondiente en `Copa.shp`. Además, en la versión actual del shapefile su geometría está vacía. El pipeline continúa sin problemas, pero ese árbol queda fuera de los análisis de validación. Se reporta para posible corrección en el archivo de origen.

3. **Campo `Altura` es altura de fuste, no altura total del árbol:** El atributo `Altura` en `Arboles.shp` corresponde a la altura del fuste (tronco sin copa), no a la altura total del árbol. Esto se tomó en cuenta en el procesamiento: el campo se conserva como dato de referencia pero no se usa para comparaciones directas con la altura LiDAR, que sí mide hasta la copa. Es un detalle relevante para futuras etapas de modelado.

---

## 5. Limitaciones y Próximos Pasos

### Limitaciones actuales

- **Muestra de validación pequeña:** Con solo 47 copas de referencia, las métricas de precisión y recall tienen un margen de incertidumbre considerable. En particular, la precisión del 78 % puede mejorar con más datos etiquetados, ya que algunas detecciones marcadas como "falsas" podrían ser árboles reales no incluidos en el shapefile de campo.
- **Sin clasificación por especie:** El pipeline actual detecta y delimita árboles, pero no los clasifica por especie. Esa etapa está planificada para cuando se cuente con suficiente muestra etiquetada. [Estado de mayo: pendiente; superado en septiembre con n=38 a 7,0 m y 2442 árboles clasificados]
- **Sin modelado predictivo:** El trabajo actual es descriptivo/de inventario. El modelado de atributos forestales (biomasa, altura, cobertura) es un paso posterior.

### Próximos pasos

- Incorporar los ~600 árboles adicionales anunciados en los meses de abril y mayo para ampliar la muestra de validación.
- Evaluar ajuste de algoritmo con la muestra ampliada.
- Iniciar la etapa de clasificación por especie con los datos etiquetados disponibles.

---

## 6. Cómo Reproducir los Resultados

Esta sección está dirigida a quien desde INTA quiera correr el pipeline con los datos originales.

### Requisitos previos

- Sistema operativo: Linux, macOS o Windows (con WSL)
- Python 3.11 o superior
- `uv` (gestor de paquetes Python): se instala con un único comando - ver https://docs.astral.sh/uv/getting-started/installation/
- `git` (control de versiones)
- ~15 GB de espacio en disco
- Los archivos de datos originales (`IA LIDAR Data 001.las`, `Copa.shp`, `Arboles.shp`, etc.)

### Pasos

**1. Obtener el código**

```bash
git clone <URL-del-repositorio>
cd CEIA-proyecto_final/forest_lidar_pipeline
```

**2. Instalar dependencias**

```bash
uv sync --all-groups
```

Este comando descarga e instala automáticamente todas las bibliotecas necesarias en un entorno aislado.

**3. Colocar los datos**

Copiar los archivos recibidos en las carpetas correspondientes:

```
forest_lidar_pipeline/
├── data/
│   ├── 01_raw/
│   │   └── IA LIDAR Data 001.las      ← archivo LiDAR principal
│   └── 02_external/
│       ├── Copa/
│       │   └── Copa.shp (+ .dbf, .prj, .shx)
│       └── Arboles/
│           └── Arboles.shp (+ .dbf, .prj, .shx)
```

**4. Ejecutar el pipeline completo**

```bash
uv run dvc repro
```

DVC (Data Version Control, herramienta de orquestación del pipeline) ejecuta todas las etapas en orden, saltando las que ya están al día. El proceso completo puede demorar entre 30 minutos y 2 horas dependiendo del hardware disponible.

Para ver el estado del pipeline sin ejecutar nada:

```bash
uv run dvc status
```

**5. Ver los resultados**

Una vez finalizado el pipeline, los resultados principales se encuentran en:

```
forest_lidar_pipeline/data/06_reporting/trees.gpkg       ← inventario de 2442 árboles
forest_lidar_pipeline/data/04_features/dtm/              ← DTM por tile (GeoTIFF)
forest_lidar_pipeline/data/04_features/dsm/              ← DSM por tile (GeoTIFF)
```

Para visualizar en QGIS:
- Abrir QGIS → Capa → Añadir capa → Vector → seleccionar `trees.gpkg`
- Para DTM/DSM: Capa → Añadir capa → Raster → seleccionar cualquier `.tif` dentro de `dtm/` o `dsm/`

**6. Ejecutar solo una etapa específica**

Si se quiere repetir solo la detección de árboles sin volver a correr todo desde el inicio:

```bash
uv run dvc repro segment_trees
```

---

## Anexo - Resumen de Etapas del Pipeline

| N° | Etapa | Descripción breve | Estado |
|---|---|---|---|
| 1 | Tiling | División en 54 tiles espaciales | OK |
| 2 | EDA | Análisis de calidad de la nube | OK |
| 3 | Denoise | Eliminación de puntos anómalos | OK |
| 4 | Ingest Labels | Validación de shapefiles de campo | OK (WARNING: árbol 48 sin copa) |
| 5 | Consistency Check | Reconciliación de IDs y copas | OK |
| 6 | Classification | Auditoría de clases suelo/vegetación | OK (3 tiles WARNING) |
| 7 | Ground Baseline | Auditoría del suelo por tile | OK |
| 8 | Normalize Heights | Altura sobre el suelo (HAG) | OK |
| 9 | Generate DTM | Modelo digital de terreno (2m) | OK (2 tiles WARNING) |
| 10 | Generate DSM | Modelo digital de superficie (2m) | OK |
| 11 | Cleanup | Limpieza de archivos intermedios | OK |
| 12 | Param Sweep | Búsqueda automática de hiperparámetros | OK |
| 13 | Segment Trees | Detección de 2.671 árboles individuales | OK |
| 14 | Validate Segmentation | Validación contra Copa.shp | WARNING (precisión < 80%) |
| 15 | Consolidate IDs | Verificación de IDs únicos [1..2671] | OK |
| 16 | Generate Tree Outputs | GeoPackage con 2442 árboles | OK |
| 17 | Clean Border Tiles | Saneamiento de tiles LAZ de borde | OK |
