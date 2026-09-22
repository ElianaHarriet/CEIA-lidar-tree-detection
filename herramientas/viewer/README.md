# Visor Web — Bosque Yuto

> Visor ligero con Leaflet + OpenStreetMap para explorar los 2442 árboles detectados sin instalar Python.

## Uso rápido

```bash
cd herramientas/viewer
python3 -m http.server 8000
# Abrir http://localhost:8000
```

O simplemente abrir `index.html` en el navegador (doble clic).

## Qué muestra

- **Mapa base**: OpenStreetMap (tiles satélite/calles)
- **Capa de árboles**: 2442 árboles con geometría de copa y ápice
- **Clasificación**: Dominante (verde) / Subdominante (naranja)
- **Transparencia**: Por probabilidad de pertenencia a Dominante
- **Imágenes de referencia**: `spatial_coverage.png`, `confusion_grupo.png`, `shap_bar.png`, `error_map.png`

## Archivos incluidos

| Archivo | Descripción |
|---------|-------------|
| `index.html` | Visor principal con Leaflet + OpenStreetMap |
| `data/trees.gpkg` | 2442 árboles con geometría (apices + copas) |
| `spatial_coverage.png` | Cobertura espacial del vuelo |
| `confusion_grupo.png` | Matriz de confusión HU7 |
| `shap_bar.png` | Importancia de variables (SHAP) |
| `error_map.png` | Mapa de errores en holdout |

## Requisitos

- Navegador moderno (Chrome, Firefox, Safari, Edge)
- Conexión a internet para tiles de OpenStreetMap
- No requiere Python ni instalación

## Datos

Los datos se cargan desde `data/trees.gpkg` (copia de `forest_lidar_pipeline/data/06_reporting/trees.gpkg`). Si se mueve la carpeta, actualizar la ruta en `index.html`.

## Desarrollo

Para desarrollo local con live-reload:

```bash
cd viewer
python3 -m http.server 8000
# http://localhost:8000
```

O con Node.js:
```bash
npx serve .
```

## Licencia

Código: MIT. Datos: propiedad de INTA Yuto, CC BY 4.0 con atribución.