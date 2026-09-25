# Bloque 06: resumen por sitio con densidad y cobertura de copas

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque consolida a nivel de sitio las métricas de conteo, densidad y cobertura que describen el bosque detectado. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. Tras segmentar 2442 árboles individuales, este bloque resume el sitio en tablas y capas espaciales listas para reporte y visualización.

Para facilitar la lectura no técnica: la densidad indica individuos por hectárea; la cobertura bruta suma el área de todas las copas aunque se superpongan; la cobertura neta mide el área ocupada por copas sin duplicar superposiciones; y el control de consistencia verifica que el conteo coincida entre etapas del pipeline.

## Objetivos de este bloque

* generar una tabla consolidada por sitio con área, conteo, densidad y cobertura de copas;
* distinguir cobertura bruta y neta con criterios reproducibles;
* validar consistencia entre segmentación y resumen por sitio con reporte auditable;
* exportar capas espaciales por tesela para análisis en GIS.

## Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. Para este bloque se usan `geopandas` y `shapely` para área, unión de copas y exportación vectorial, `laspy` con `lazrs` para lectura de rectángulos envolventes de teselas en formato `.laz` cuando existe el directorio de entrada, `pyarrow` para tabulares intermedios y `pyyaml` para parámetros de `params.yaml`. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

## Componentes del cálculo

### Cálculo de área del sitio

Módulo: `steps/06_site_summary/site_area_calculator.py`.

El área total del sitio se calcula con dos métodos y con respaldo automático.

#### Método principal desde el rectángulo envolvente de teselas

Función: `calculate_site_area_from_tiles(tiles_dir)`.

Pasos:

* lee todos los archivos `.laz` del directorio;
* calcula el rectángulo envolvente global con mínimos y máximos de todas las teselas;
* retorna el área en metros cuadrados y en hectáreas.

Ventaja: representa el área efectivamente procesada por el pipeline.

#### Método de respaldo desde el GeoPackage

Función: `calculate_site_area_from_gpkg(gpkg_path, layer="apices")`.

Se usa cuando no hay teselas disponibles y calcula el rectángulo envolvente desde la capa de árboles en `trees.gpkg`.

Ventaja: siempre disponible si existe el GeoPackage.

Salida de referencia:

```json
{
  "area_m2": 405000.0,
  "area_ha": 40.5,
  "method": "from_tiles",
  "n_tiles": 54
}
```

### Cálculo de cobertura de copas

Módulo: `steps/06_site_summary/crown_coverage_calculator.py`.

Este módulo calcula cobertura con y sin superposición.

#### Cobertura bruta

Definición: suma de las áreas individuales de todas las copas.

Cálculo: suma del área de cada copa.

Característica: puede superar el 100 por ciento del área del sitio si hay superposición.

#### Cobertura neta

Definición: área de la unión de todas las copas sin duplicar superposición.

Cálculo: área de la unión de geometrías con `unary_union`.

Característica: representa la cobertura efectiva del sitio y siempre resulta menor o igual que 100 por ciento.

Salida de referencia:

```json
{
  "crown_area_total_m2": 620201.73,
  "crown_area_total_ha": 62.02,
  "crown_area_union_m2": 385000.0,
  "crown_area_union_ha": 38.5,
  "coverage_pct_gross": 153.1,
  "coverage_pct_net": 95.1
}
```

Ejemplo de superposición: si dos copas de 100 metros cuadrados se superponen en 50 metros cuadrados, la cobertura bruta es 200 metros cuadrados y la neta es 150 metros cuadrados.

### Controles de consistencia

Este control valida coherencia entre segmentación, con HU3, y resumen por sitio, con HU4.

Chequeos realizados:

```python
# conteo debe coincidir entre fuentes
n_trees_tree_outputs_report  # de tree_outputs_report.json con HU3
n_trees_apices_layer         # de trees.gpkg capa apices
n_trees_crowns_layer         # de trees.gpkg capa crowns

# diferencia porcentual
diff_pct = abs(n_report - n_apices) / n_report * 100

# estado
status = "OK" si hay coincidencia exacta, "WARNING" en caso contrario
```

Criterio de aceptación:

* `OK` cuando los tres conteos coinciden de forma exacta;
* `WARNING` cuando hay discrepancias con `diff_pct` mayor que cero.

## Flujo de ejecución

```{mermaid}
graph TD
    A[Teselas LAZ] --> B[Calcular area del sitio]
    C[trees.gpkg] --> D[Cargar apices y copas]
    E[tree_outputs_report.json] --> F[Cargar conteo de arboles]
    B --> G[Calcular densidad]
    D --> G
    D --> H[Calcular cobertura]
    B --> H
    F --> I[Control de consistencia]
    D --> I
    G --> J[Construir reporte]
    H --> J
    I --> J
    J --> K[Tabla CSV]
    J --> L[Reporte JSON]
```

## Salidas del bloque

### Tabla en formato CSV

Ruta: `data/06_reporting/site_summary_table.csv`.

Desvío documentado respecto del Charter: no se genera carpeta con sello temporal ni tabla en Parquet; la trazabilidad la dan `dvc.lock` (etapa `generate_site_summary`) más el historial git, y la tabla vive en CSV más GeoJSON.

Tabla simplificada para análisis rápido:

```text
site,area_ha,n_individuos,densidad_ind_ha,crown_area_gross_ha,crown_area_net_ha,coverage_pct_net
IA_LIDAR_Data_001,55.32,2442,44.14,62.02,34.89,63.07
```

La cobertura bruta (112,11 %) supera el 100 % porque suma copas superpuestas; la neta (63,07 %) descuenta la unión y es la referencia operativa.

### Reporte en formato JSON

Ruta: `data/06_reporting/site_summary_report.json`.

Reporte completo con metadatos y controles de calidad:

```json
{
  "status": "OK",
  "site": {
    "name": "IA_LIDAR_Data_001",
    "area_ha": 55.32,
    "area_m2": 553184.27,
    "calculation_method": "from_tiles"
  },
  "trees": {
    "n_individuos": 2442,
    "densidad_ind_ha": 44.14
  },
  "coverage": {
    "crown_area_total_m2": 620201.73,
    "crown_area_union_m2": 348920.68,
    "coverage_pct_gross": 112.11,
    "coverage_pct_net": 63.07
  },
  "quality_checks": {
    "consistency_hu3_vs_hu4": {
      "n_trees_tree_outputs_report": 2442,
      "n_trees_apices_layer": 2442,
      "n_trees_crowns_layer": 2442,
      "match": true,
      "diff_pct": 0.0
    }
  }
}
```

### Capa espacial en formato GeoJSON por tesela

Ruta: `data/06_reporting/site_summary_tiles.geojson`.

Capa geoespacial con geometrías de teselas y métricas asociadas para análisis en GIS.

Estructura de referencia:

```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "properties": {
        "site": "IA_LIDAR_Data_001",
        "tile": "IA_LIDAR_Data_001_tile_000_001",
        "area_ha": 0.10,
        "n_individuos": 8,
        "densidad_ind_ha": 83.65,
        "crown_area_gross_ha": 0.03,
        "crown_area_net_ha": 0.01,
        "coverage_pct_net": 14.6
      },
      "geometry": {
        "type": "Polygon",
        "coordinates": [[ "..." ]]
      }
    }
  ]
}
```

Uso recomendado:

* abrir en QGIS o ArcGIS para visualización espacial;
* crear mapas de densidad y cobertura por tesela;
* identificar teselas con valores atípicos.

Configuración:

```yaml
site_summary:
  export_geojson: true
```

Nota: la segmentación consume el bloque `segmentation` de `params.yaml`. El barrido de hiperparámetros queda como paso manual para actualizar esos valores cuando resulte necesario.

## Métricas de referencia

Conjunto: IA LIDAR Data 001 con cerca de 40 hectáreas en Yungas, Jujuy.

| Métrica | Valor | Interpretación |
|---|---|---|
| árboles detectados | 2442 | total de individuos tras deduplicación |
| densidad | cerca de 60 individuos por hectárea | densidad alta, propia de bosque nativo maduro |
| cobertura bruta | cerca de 155 por ciento | indica superposición significativa de copas |
| cobertura neta | cerca de 95 por ciento | cobertura muy alta del sitio |
| área media de copa | 254 metros cuadrados | cerca de 16 metros de diámetro promedio |

## Consideraciones técnicas

### Área del sitio

* método preferido: desde teselas LAZ por mayor precisión;
* respaldo: desde rectángulo envolvente de `trees.gpkg` cuando no hay teselas;
* limitación: el rectángulo envolvente puede incluir áreas sin árboles.

### Superposición de copas

* resulta normal que la cobertura bruta supere a la neta;
* en bosques densos es esperable que la bruta alcance entre 130 y 180 por ciento del área;
* una alta superposición sugiere competencia por luz.

### Consistencia

* umbral sugerido con diferencia porcentual menor o igual que uno por ciento, aunque en la implementación actual se valida coincidencia exacta;
* causas posibles de discrepancia: cambios en parámetros de segmentación, reclasificación de árboles de borde o inconsistencias en deduplicación.

## Reproducibilidad y configuración

### Ejecución como etapa de DVC

Antes de ejecutar conviene verificar que `params.yaml` refleje el nombre del sitio, si requiere forzado, y los umbrales de densidad y cobertura deseados. Luego se usa:

```bash
uv run dvc repro generate_site_summary
```

### Ejecución directa

```bash
uv run python steps/06_site_summary/generate_site_summary.py
```

### Configuración en `params.yaml`

```yaml
site_summary:
  site_name_override: null  # o "Custom_Site_Name" si requiere nombre específico
  expected_min_density_ind_ha: 20.0
  expected_min_coverage_pct: 70.0
```

Detección automática de `site_name`:

1. extrae el nombre del primer archivo LAZ y, si contiene `_tile_`, conserva solo el prefijo previo, por ejemplo desde `IA_LIDAR_Data_001_tile_000_001.laz` deriva `IA_LIDAR_Data_001`;
2. si no hay `_tile_`, remueve sufijos numéricos del tipo `_001`;
3. si no resulta posible, usa el nombre del directorio padre de teselas;
4. como respaldo final usa `site`.

## Pruebas

Pruebas ubicadas en `tests/04_features/`:

```bash
uv run pytest tests/04_features/ -v
uv run pytest tests/04_features/test_site_area_calculator.py -v
uv run pytest tests/04_features/test_crown_coverage_calculator.py -v
uv run pytest tests/04_features/test_generate_site_summary.py -v
```

Cobertura de referencia:

* `site_area_calculator.py` con 97 por ciento;
* `crown_coverage_calculator.py` con 100 por ciento;
* `generate_site_summary.py` con 98 por ciento.

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---|---|---|
| área del sitio | desde rectángulo envolvente de `trees.gpkg` | desde teselas LAZ representa mejor el área efectivamente procesada |
| cobertura | reportar solo cobertura bruta | la cobertura neta evita sobreestimar por superposiciones |
| formato espacial | shapefile | GeoJSON simplifica intercambio y visualización web y en GIS |

## Lecciones aprendidas

1. La cobertura bruta y la neta deben reportarse juntas para evitar interpretaciones erradas.
2. Los controles de consistencia entre segmentación y resumen por sitio detectan rápido desalineaciones de conteo.
3. Detectar el nombre del sitio desde las teselas reduce errores manuales de nomenclatura.

## Referencias cruzadas

* plan de proyecto: sección HU4 en sprint cinco del plan;
* criterios de aceptación: ver Product Backlog con HU4;
* segmentación y deduplicación de árboles: [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md)
* esquema de salidas de reporting: [../reporting/outputs_reference.md](../reporting/outputs_reference.md)
* estructura sugerida de tesis: `misc/thesis_structure.md` en el repositorio
* índice de visuales para informe: `misc/figures_index.md` en el repositorio

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
