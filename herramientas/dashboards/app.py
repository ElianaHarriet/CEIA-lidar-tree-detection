import streamlit as st
import pandas as pd
import geopandas as gpd
from pathlib import Path

st.set_page_config(page_title="Bosque Yuto — Dashboard", layout="wide")
st.title("Bosque Yuto — Dashboard forestal")

data_dir = Path("../forest_lidar_pipeline/data/06_reporting")
if not data_dir.exists():
    data_dir = Path("forest_lidar_pipeline/data/06_reporting")

tab1, tab2, tab3, tab4 = st.tabs(["Mapa", "Tabla", "SHAP", "Errores"])

with tab1:
    st.header("Mapa con 2442 árboles")
    st.write("Coloreado por Dominante (verde) y Subdominante (naranja). Requiere geopandas y folium para mapa interactivo, o abrir en QGIS.")
    try:
        gdf = gpd.read_file(data_dir / "species_predictions.gpkg")
        st.write(gdf["predicted_species"].value_counts())
        st.map(gdf.head(100))  # fallback
    except Exception as e:
        st.warning(f"Mapa interactivo requiere dependencias: {e}")

with tab2:
    st.header("Tabla por árbol")
    try:
        csv = data_dir / "../04_features/tree_features.csv"
        if not csv.exists():
            csv = Path("forest_lidar_pipeline/data/04_features/tree_features.csv")
        df = pd.read_csv(csv)
        st.dataframe(df.head(100))
        st.write(f"{len(df)} árboles con {len(df.columns)} columnas")
    except Exception as e:
        st.warning(str(e))

with tab3:
    st.header("SHAP — Importancia")
    try:
        st.image(str(data_dir / "shap_grupo/shap_bar.png"), caption="Impacto medio por variable")
        shap_rank = pd.read_csv(data_dir / "shap_grupo/shap_rank.csv")
        st.dataframe(shap_rank.head(10))
    except Exception as e:
        st.warning(str(e))

with tab4:
    st.header("Errores")
    try:
        st.image(str(data_dir / "error_analysis/error_map.png"), caption="Mapa de errores 12 árboles de prueba")
        err = gpd.read_file(data_dir / "error_analysis/errors.gpkg")
        st.write(err[["treeID", "predicted_species", "error_type"]].head(12))
    except Exception as e:
        st.warning(str(e))
