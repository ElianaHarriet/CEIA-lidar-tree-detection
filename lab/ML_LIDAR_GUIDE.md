# Machine Learning con Datos LiDAR

## 1. Enfoques Comunes

### Clasificación punto a punto
Cada punto se clasifica individualmente (vegetación, suelo, edificios, etc.)
- Input: Features por punto + features de vecindario
- Output: Clase del punto
- Modelos: Random Forest, XGBoost, KNN

### Segmentación de objetos
Identificar objetos completos (árboles individuales, edificios)
- Input: Grupos de puntos
- Output: Segmentos con labels
- Modelos: DBSCAN + clasificador, Instance Segmentation

### Predicción de métricas
Regresión para estimar altura de árboles, biomasa, volumen forestal
- Input: Aggregaciones espaciales (métricas por parcela)
- Output: Valor continuo
- Modelos: Regresión (RF, XGBoost, Neural Networks)

## 2. Features Típicas

### Features por punto (ya disponibles)
- X, Y, Z (coordenadas espaciales)
- Intensidad
- RGB (red, green, blue)
- return_number (primer/segundo/último retorno)
- number_of_returns
- classification (si existe)

### Features de vecindario (calculadas)
- **Altura normalizada**: Z - Z_min del vecindario
- **Densidad local**: N° puntos en radio R / volumen
- **Planaridad**: Qué tan plana es la superficie local
- **Curvatura**: Cambio de dirección de la superficie
- **Varianza en Z**: Rugosidad vertical
- **Distancia a k-NN**: Spacing entre puntos

### Features estadísticas (por ventana/parcela)
- Percentiles de altura (p10, p25, p50, p75, p90, p95, p99)
- Altura máxima, mínima, media
- Densidad de puntos por estrato vertical
- Coeficiente de variación de altura
- Skewness y kurtosis de distribución de altura

## 3. Preprocesamiento

### Normalización de alturas
```python
# Restar elevación del suelo (DTM)
df['z_norm'] = df['Z'] - df['Z'].min()
# O mejor: usar ground points clasificados
ground_z = df[df['classification'] == 2]['Z'].mean()
df['z_norm'] = df['Z'] - ground_z
```

### Cálculo de features de vecindario
```python
from sklearn.neighbors import NearestNeighbors

# k vecinos más cercanos
k = 10
nbrs = NearestNeighbors(n_neighbors=k).fit(df[['X', 'Y', 'Z']])
distances, indices = nbrs.kneighbors(df[['X', 'Y', 'Z']])

# Densidad local (inverso de distancia promedio)
df['density'] = 1 / distances[:, 1:].mean(axis=1)

# Varianza en Z del vecindario
z_values = df['Z'].values
df['z_std_local'] = np.array([z_values[idx[1:]].std() for idx in indices])

# Planaridad (usando PCA de coordenadas locales)
from sklearn.decomposition import PCA
def compute_planarity(points):
    pca = PCA(n_components=3)
    pca.fit(points)
    eigenvalues = pca.explained_variance_
    return 1 - eigenvalues[2] / eigenvalues.sum()

df['planarity'] = [compute_planarity(df.iloc[idx[1:]][['X','Y','Z']].values) 
                    for idx in indices]
```

### Normalización de features
```python
from sklearn.preprocessing import StandardScaler

# Features numéricas
features = ['X', 'Y', 'Z', 'intensity', 'z_norm', 'density', 'z_std_local']
scaler = StandardScaler()
df[features] = scaler.fit_transform(df[features])
```

## 4. Modelos Recomendados

### Random Forest (punto de partida)
```python
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

# Features y target
X = df[['X', 'Y', 'Z', 'intensity', 'red', 'green', 'blue', 
        'z_norm', 'density', 'z_std_local']]
y = df['classification']

# Split
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.3)

# Entrenar
rf = RandomForestClassifier(n_estimators=100, max_depth=20, n_jobs=-1)
rf.fit(X_train, y_train)

# Evaluar
from sklearn.metrics import classification_report, confusion_matrix
y_pred = rf.predict(X_test)
print(classification_report(y_test, y_pred))
```

### XGBoost (mejor performance)
```python
import xgboost as xgb

# Modelo
xgb_model = xgb.XGBClassifier(
    n_estimators=200,
    max_depth=10,
    learning_rate=0.1,
    subsample=0.8,
    colsample_bytree=0.8,
    n_jobs=-1
)
xgb_model.fit(X_train, y_train)

# Feature importance
import matplotlib.pyplot as plt
xgb.plot_importance(xgb_model, max_num_features=10)
plt.show()
```

### PointNet (Deep Learning)
Para casos avanzados con muchos datos:
```python
# Requiere TensorFlow/PyTorch
# Arquitectura especializada para point clouds
# Input: (N, 3) coordenadas + features
# Ventaja: No requiere ordenamiento de puntos
```

## 5. Alternativas de Representación

### Voxelización (grid 3D)
```python
from scipy.stats import binned_statistic_dd

# Definir grid 3D
voxel_size = 1.0  # 1m de resolución
bins = [
    np.arange(df['X'].min(), df['X'].max(), voxel_size),
    np.arange(df['Y'].min(), df['Y'].max(), voxel_size),
    np.arange(df['Z'].min(), df['Z'].max(), voxel_size)
]

# Asignar puntos a voxels
voxel_grid, edges, binnumber = binned_statistic_dd(
    df[['X','Y','Z']].values,
    values=df['intensity'].values,
    statistic='mean',
    bins=bins
)
# Luego usar CNN 3D
```

### Rasterización (proyección 2D)
```python
import rasterio
from rasterio.transform import from_bounds

# Generar DSM (Digital Surface Model)
resolution = 0.5  # 0.5m
x_min, x_max = df['X'].min(), df['X'].max()
y_min, y_max = df['Y'].min(), df['Y'].max()

# Grid 2D
x_bins = np.arange(x_min, x_max, resolution)
y_bins = np.arange(y_min, y_max, resolution)

# Altura máxima por celda
dsm, _, _ = np.histogram2d(
    df['X'], df['Y'],
    bins=[x_bins, y_bins],
    weights=df['Z']
)
counts, _, _ = np.histogram2d(df['X'], df['Y'], bins=[x_bins, y_bins])
dsm = dsm / (counts + 1e-10)

# Guardar como raster para CNN
```

## 6. Estrategias de Sampling

### Para datasets grandes
```python
# Subsampleo estratificado por clase
from sklearn.model_selection import StratifiedShuffleSplit

splitter = StratifiedShuffleSplit(n_splits=1, train_size=0.1)
for train_idx, _ in splitter.split(df, df['classification']):
    df_sample = df.iloc[train_idx]

# O spatial sampling (mantener estructura espacial)
from sklearn.cluster import KMeans
kmeans = KMeans(n_clusters=1000)
clusters = kmeans.fit_predict(df[['X', 'Y']])
df_sample = df.groupby(clusters).sample(n=100)  # 100 pts por cluster
```

## 7. Validación

### Cross-validation espacial
```python
# NO usar CV aleatorio (autocorrelación espacial)
# Dividir por bloques espaciales

n_blocks = 5
x_bins = np.array_split(np.sort(df['X'].unique()), n_blocks)
y_bins = np.array_split(np.sort(df['Y'].unique()), n_blocks)

# CV por bloque
for i in range(n_blocks):
    test_mask = (df['X'] >= x_bins[i][0]) & (df['X'] <= x_bins[i][-1])
    train_mask = ~test_mask
    # Entrenar y evaluar
```

## 8. Métricas de Evaluación

```python
from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    cohen_kappa_score,
    confusion_matrix
)

# Accuracy global
acc = accuracy_score(y_test, y_pred)

# Por clase
precision, recall, f1, support = precision_recall_fscore_support(
    y_test, y_pred, average=None
)

# Kappa (importante para datos desbalanceados)
kappa = cohen_kappa_score(y_test, y_pred)

# Confusion matrix
cm = confusion_matrix(y_test, y_pred)
```

## 9. Librerías Útiles

- **laspy**: Leer/escribir archivos LAS
- **scikit-learn**: Modelos ML clásicos
- **xgboost/lightgbm**: Gradient boosting
- **open3d**: Procesamiento de point clouds
- **pdal**: Pipeline processing de LiDAR
- **whitebox**: Herramientas geoespaciales
- **torch-geometric**: GNN para point clouds
- **torch-points3d**: Framework para deep learning en 3D

## 10. Pipeline Típico

1. **Carga y exploración**: laspy, visualización 3D
2. **Preprocesamiento**: normalizar alturas, filtrar outliers
3. **Feature engineering**: calcular features de vecindario
4. **Sampling**: reducir dataset si es muy grande
5. **Split espacial**: train/validation/test por regiones
6. **Entrenamiento**: RF/XGBoost con GridSearch
7. **Evaluación**: métricas por clase, confusion matrix
8. **Predicción**: clasificar todos los puntos
9. **Post-procesamiento**: filtro espacial, suavizado
10. **Export**: LAS con nueva clasificación, shapefiles, rasters

---

## Referencias y Recursos Adicionales

### Papers importantes
- PointNet: Deep Learning on Point Sets for 3D Classification and Segmentation (Qi et al., 2017)
- RandLA-Net: Efficient Semantic Segmentation of Large-Scale Point Clouds (Hu et al., 2020)

### Datasets públicos
- ISPRS Benchmark: http://www2.isprs.org/commissions/comm3/wg4/
- Semantic3D: http://www.semantic3d.net/
- DALES (Aerial LiDAR): https://udayton.edu/engineering/research/centers/vision_lab/research/was_data_analysis_and_processing/dale.php

### Tutoriales
- LiDAR processing in Python: https://github.com/mactrem/LiDAR-Processing-Tutorial
- Point Cloud Deep Learning: https://github.com/QingyongHu/SoTA-Point-Cloud
