# Dashboard Streamlit — Bosque Yuto

Dashboard interactivo con 4 pestañas para explorar resultados del pipeline.

## Ejecución

```bash
cd herramientas/dashboards
uv run --with streamlit --with pandas --with geopandas --with plotly --with shap streamlit run app.py --server.headless true --server.port 8501
```

Abre en: http://localhost:8501

## Pestañas

| Pestaña | Contenido |
|---------|-----------|
| **Mapa** | Mapa interactivo con `geopandas` + `folium`, 2442 árboles coloreados por grupo (Dominante/Subdominante) |
| **Tabla** | Tabla interactiva con `tree_features.csv` (2442 filas × 29 columnas), filtros y ordenamiento |
| **SHAP** | Gráfico de barras `shap_bar.png` + tabla `shap_rank.csv` (top 15 features) |
| **Errores** | Mapa de errores `error_map.png` + tabla `errors.gpkg` con tipo de error por árbol |

## Dependencias

```bash
uv run --with streamlit --with pandas --with geopandas --with plotly --with shap streamlit run app.py --server.headless true --server.port 8501
```

## Archivos de datos requeridos

| Archivo | Ruta relativa |
|---------|---------------|
| `tree_features.csv` | `../forest_lidar_pipeline/data/04_features/tree_features.csv` |
| `species_predictions.gpkg` | `../forest_lidar_pipeline/data/06_reporting/species_predictions.gpkg` |
| `shap_grupo/shap_bar.png` | `../forest_lidar_pipeline/data/06_reporting/shap_grupo/shap_bar.png` |
| `error_analysis/error_map.png` | `../forest_lidar_pipeline/data/06_reporting/error_analysis/error_map.png` |
| `error_analysis/errors.gpkg` | `../forest_lidar_pipeline/data/06_reporting/error_analysis/errors.gpkg` |

## Estructura de pestañas

```python
tab1, tab2, tab3, tab4 = st.tabs(["Mapa", "Tabla", "SHAP", "Errores"])

with tab1:
    st.header("Mapa de árboles")
    # folium map con species_predictions.gpkg

with tab2:
    st.header("Tabla de características")
    st.dataframe(df)  # tree_features.csv

with tab3:
    st.header("Importancia SHAP")
    st.image("shap_bar.png")
    st.dataframe(shap_rank_df.head(15))

with tab4:
    st.header("Análisis de errores")
    st.image("error_map.png")
    st.dataframe(errors_gdf[["treeID", "error_type"]])
```

## Requisitos

```bash
uv run --with streamlit --with pandas --with geopandas --with plotly --with shap streamlit run app.py --server.headless true --server.port 8501
```

## Licencia

Código: MIT. Datos: INTA Yuto (CC BY 4.0 con atribución).