# Site Summary Generation (HU4)

Generación de tabla consolidada por sitio con métricas de conteo, densidad y cobertura de copas.

---

## Objetivo

Generar un resumen a nivel de sitio que consolide:
- Conteo de árboles individuales
- Densidad (individuos por hectárea)
- Cobertura de copas (bruta y neta)
- Validaciones de consistencia entre etapas del pipeline

---

## Componentes

### 1. Site Area Calculator

**Módulo:** `steps/06_site_summary/site_area_calculator.py`

Calcula el área total del sitio usando dos métodos con fallback automático:

#### Método primario: From Tiles Bbox
```python
calculate_site_area_from_tiles(tiles_dir)
```
- Lee todos los archivos `.laz` en el directorio
- Calcula el bounding box global (min/max de todos los tiles)
- Retorna área en m² y hectáreas
- **Ventaja:** Representa el área realmente procesada por el pipeline

#### Método fallback: From GeoPackage Bbox
```python
calculate_site_area_from_gpkg(gpkg_path, layer="apices")
```
- Se usa cuando no hay tiles disponibles
- Calcula bbox desde la capa de árboles en trees.gpkg
- **Ventaja:** Siempre disponible si existe el GeoPackage

**Output:**
```json
{
  "area_m2": 405000.0,
  "area_ha": 40.5,
  "method": "from_tiles",
  "n_tiles": 54
}
```

---

### 2. Crown Coverage Calculator

**Módulo:** `steps/06_site_summary/crown_coverage_calculator.py`

Calcula métricas de cobertura de copas considerando superposiciones.

#### Cobertura Bruta (Gross Coverage)
- **Definición:** Suma de las áreas individuales de todas las copas
- **Cálculo:** `sum(crown.area for crown in crowns)`
- **Característica:** Puede exceder 100% del área del sitio si hay superposición

#### Cobertura Neta (Net Coverage)
- **Definición:** Área de la unión de todas las copas (sin superposición)
- **Cálculo:** `crowns.unary_union.area`
- **Característica:** Representa la cobertura real del sitio (siempre ≤ 100%)

**Output:**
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

**Ejemplo de superposición:**
- Si dos copas de 100 m² se superponen en 50 m²:
  - Cobertura bruta = 200 m²
  - Cobertura neta = 150 m²

---

### 3. Consistency Checks

Valida la consistencia entre etapas HU3 (segmentación) y HU4 (site summary).

**Chequeos realizados:**
```python
# 1. Conteo debe coincidir entre:
n_trees_tree_outputs_report  # De tree_outputs_report.json (HU3)
n_trees_apices_layer         # De trees.gpkg capa apices
n_trees_crowns_layer         # De trees.gpkg capa crowns

# 2. Calcular diferencia porcentual
diff_pct = |n_report - n_apices| / n_report * 100

# 3. Determinar status
status = "OK" if all_match else "WARNING"
```

**Criterio de aceptación:**
- ✅ **OK:** Los tres conteos coinciden exactamente
- ⚠️ **WARNING:** Hay discrepancias (diff_pct > 0)

---

## Flujo de Ejecución

```mermaid
graph TD
    A[Tiles LAZ] --> B[Calculate Site Area]
    C[trees.gpkg] --> D[Load Apices & Crowns]
    E[tree_outputs_report.json] --> F[Load Tree Count]
    B --> G[Compute Density]
    D --> G
    D --> H[Calculate Coverage]
    B --> H
    F --> I[Consistency Check]
    D --> I
    G --> J[Build Report]
    H --> J
    I --> J
    J --> K[CSV Table]
    J --> L[JSON Report]
```

---

## Outputs

### 1. CSV Table
**Path:** `data/06_reporting/site_summary_table.csv`

Tabla simplificada para análisis rápido:

```csv
site,area_ha,n_individuos,densidad_ind_ha,crown_area_gross_ha,crown_area_net_ha,coverage_pct_net
IA_LIDAR_Data_001,40.5,2442,60.3,62.02,38.5,95.1
```

### 2. JSON Report
**Path:** `data/06_reporting/site_summary_report.json`

Reporte completo con metadatos y quality checks:

```json
{
  "status": "OK",
  "site": {
    "name": "IA_LIDAR_Data_001",
    "area_ha": 40.5,
    "area_m2": 405000,
    "calculation_method": "from_tiles"
  },
  "trees": {
    "n_individuos": 2442,
    "densidad_ind_ha": 60.3
  },
  "coverage": {
    "crown_area_total_m2": 620201.73,
    "crown_area_union_m2": 385000.0,
    "coverage_pct_gross": 153.1,
    "coverage_pct_net": 95.1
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

### 4. GeoJSON Spatial Layer
**Path:** `data/06_reporting/site_summary_tiles.geojson`

Capa geoespacial con geometrías de tiles y métricas asociadas para análisis espacial en GIS.

**Estructura:**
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
        "coordinates": [[...]]
      }
    }
  ]
}
```

**Uso:**
- Abrir en QGIS/ArcGIS para visualización espacial
- Crear mapas de densidad y cobertura por tile
- Identificar tiles con valores atípicos

**Configuración:**
```yaml
site_summary:
  export_geojson: true
```

> Nota: la segmentación consume el bloque `segmentation:` de `params.yaml`. El sweep de hiperparámetros queda como paso manual para actualizar esos valores cuando quieras.

---

## Métricas de Referencia

**Dataset:** IA_LIDAR_Data_001 (~40 ha, Yungas Jujuy)

| Métrica | Valor | Interpretación |
|---------|-------|----------------|
| Árboles detectados | 2.442 | Total de individuos tras deduplicación |
| Densidad | ~60 ind/ha | Densidad alta, bosque nativo maduro |
| Cobertura bruta | ~155% | Indica superposición significativa de copas |
| Cobertura neta | ~95% | Excelente cobertura del sitio |
| Área media de copa | 254 m² | ~16m de diámetro promedio |

---

## Consideraciones Técnicas

### 1. Área del Sitio
- **Método preferido:** Desde tiles LAZ (más preciso)
- **Fallback:** Desde bbox de trees.gpkg (siempre disponible)
- **Limitación:** El bbox puede incluir áreas sin árboles

### 2. Superposición de Copas
- **Normal:** Cobertura bruta > cobertura neta
- **Esperado en bosques densos:** Gross puede ser 130-180% del área
- **Interpretación:** Alta superposición = competencia por luz

### 3. Consistencia
- **Threshold sugerido:** diff_pct ≤ 1% (actualmente se valida exact match)
- **Causas de discrepancia:**
  - Cambios en parámetros de segmentación
  - Reclasificación de árboles de borde
  - Bugs en deduplicación

---

## Uso

### Ejecutar como stage DVC:
```bash
uv run dvc repro generate_site_summary
```

### Ejecutar standalone:
```bash
uv run python steps/06_site_summary/generate_site_summary.py
```

### Configuración en params.yaml:
```yaml
site_summary:
  # Site name will be auto-detected from LAZ filename or directory
  # Only set site_name_override if you need a specific name
  site_name_override: null  # or "Custom_Site_Name"
  expected_min_density_ind_ha: 20.0
  expected_min_coverage_pct: 70.0
```

**Auto-detección de site_name:**
1. Extrae nombre del primer archivo LAZ.
  Si contiene `_tile_`, conserva solo el prefijo anterior (ej: `_tile_000_001`)
2. Si no hay `_tile_`, remueve sufijos numéricos tipo `_001`
3. Si falla, usa el nombre del directorio padre de tiles
4. Fallback: usa "site"

Ejemplo: `IA_LIDAR_Data_001_tile_000_001.laz` → site_name = `IA_LIDAR_Data_001`

---

## Testing

Tests ubicados en: `tests/04_features/`

```bash
# Ejecutar todos los tests de site summary
uv run pytest tests/04_features/ -v

# Tests individuales
uv run pytest tests/04_features/test_site_area_calculator.py -v
uv run pytest tests/04_features/test_crown_coverage_calculator.py -v
uv run pytest tests/04_features/test_generate_site_summary.py -v
```

**Coverage:**
- `site_area_calculator.py`: 97%
- `crown_coverage_calculator.py`: 100%
- `generate_site_summary.py`: 98%

---

## Alternativas Consideradas

| Aspecto | Alternativa | Razon de descarte |
|---------|-------------|-------------------|
| Area del sitio | Desde bbox de `trees.gpkg` | desde tiles LAZ representa mejor area efectivamente procesada |
| Cobertura | Reportar solo cobertura bruta | cobertura neta evita sobreestimar por superposiciones |
| Formato espacial | Shapefile | GeoJSON simplifica intercambio y visualizacion web/GIS |

## Lecciones Aprendidas

1. Cobertura bruta y neta deben reportarse juntas para evitar interpretaciones erradas.
2. Los chequeos de consistencia HU3-HU4 detectan rapido desalineaciones de conteo.
3. Auto-detectar `site_name` desde tiles reduce errores manuales de nomenclatura.

---

## Referencias

- **Project Charter:** Sección HU4 (Sprint 5)
- **Criterios de aceptación:** Ver Product Backlog, HU4
- **Related modules:**
  - `steps/05_segmentation/generate_tree_outputs.py` (HU3)
  - `steps/05_segmentation/border_dedup.py` (deduplicación)

## Referencias cruzadas

- Segmentación y deduplicación de árboles: [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md)
- Esquema de salidas de reporting: [../reporting/outputs_reference.md](../reporting/outputs_reference.md)
- Estructura sugerida de tesis: [../informes/thesis_structure.md](../informes/thesis_structure.md)
- Índice de visuales para informe: [../informes/figures_index.md](../informes/figures_index.md)
