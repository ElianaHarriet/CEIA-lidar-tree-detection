
# Resultados

> Esta página resume el desempeño alcanzado en la primera versión del pipeline, evaluada en septiembre de 2026. La evaluación sigue el criterio de spatial cross-validation dentro del sitio acordado en la planificación, con métricas por pliegue, conjunto de prueba independiente y análisis de errores.

Esta guía está escrita para un público no técnico. Cada métrica se explica con una comparación intuitiva y se deriva el detalle estadístico a la bitácora.

Si todavía no abriste la herramienta, la [guía de onboarding](onboarding.md) te lleva de cero a ver el mapa y leer un árbol.

## Resumen en lenguaje accesible

El sistema clasifica cada árbol en dos grupos ecológicos. El grupo dominante reúne quebracho colorado y lapacho, que sobresalen del dosel. El codominante reúne las tres especies restantes. Esta división responde a la necesidad de contar con clases balanceadas cuando el número de árboles etiquetados es reducido.

Con los 38 árboles etiquetados disponibles, el modelo principal acierta en siete de cada diez casos cuando se promedia la spatial cross-validation y en seis de cada diez cuando se evalúa en una zona desconocida para el modelo, apartada exclusivamente para prueba al norte del predio. Ese segundo seis de cada diez equivale a acertar 7 de 12 árboles: con una muestra tan chica, un solo árbol cambia el resultado ocho puntos y el margen de error es amplio. Sirve para confirmar que el modelo generaliza a una zona que no vio, no para afirmar una precisión exacta. La versión que intenta distinguir las cinco especies por separado aún necesita más ejemplos; la estimación indica un mínimo de 58 árboles bien distribuidos para alcanzar un desempeño estable.

### Qué queda fuera de la evaluación

El inventario de campo registra 48 árboles, pero solo 38 pudieron evaluarse. Ochos quedaron sin pareja en la segmentación y dos (el 25 y el 34) no llegaron al archivo de cruce. Los diez excluidos no son un recorte arbitrario: son los más bajos y finos del predio, con un perímetro medio de 1,2 a 1,3 m contra 1,7 m de los evaluados, y una altura media de 3,0 a 3,8 m contra 5,0 m. La segmentación tiene más dificultad con los árboles pequeños, y la evaluación se hizo sobre los que encontró. El desempeño reportado es entonces una cota favorable: no incluye los casos en los que el segmentador no logró aislar el árbol.

### Por qué la segmentación deja afuera a los árboles pequeños

No es un fallo occasional sino una consecuencia foreseeable de los umbrales que usa el segmentador. Hay tres que actúan en contra de los árboles chicos:

| Umbral | Valor | Efecto sobre los árboles pequeños |
|---|---|---|
| `hmin` | 3,0 m | Un árbol más bajo no se considera para ser segmentado. Los excluidos miden entre 3,0 y 3,8 m, justo sobre el umbral. |
| `min_crown_area_m2` | 10,0 m² | La copa debe superar los 10 m². Un árbol de 1,2 a 1,3 m de perímetro tiene una copa de unos pocos m², muy por debajo. |
| `dedup_apex_dist_m` | 10,0 m | Dos candidatos a árbol a menos de 10 m se funden en uno. Un renoval que crece bajo la copa de un árbol grande se descarta como duplicado. |

Los tres umbrales son razonables para el objetivo principal del proyecto, que es contar árboles maduros del dosel. El efecto secundario es que el renoval y los arbolitos del sotobosque quedan fuera, y con ellos la parte de la población que más se aparta de los 38 evaluados.

Esta limitación **no se corrige en esta versión**. No se cuenta con la información de campo necesaria para dimensionarla con precisión: haría falta etiquetar en campo los diez árboles excluidos y sus vecinos inmediatos para saber a qué grupo pertenecen y si el segmentador podría incorporarlos con los umbrales ajustados. Lo que sí puede sostenerse sin esa información es la dirección del efecto: si los diez se incluyeran con su grupo real, el denominador pasaría de 38 a 48 y el desempeño reportado dejaría de ser una cota favorable para volverse una medición representativa del predio completo. Queda registrada como limitación conocida y trabajo pendiente para una versión futura.

## Grupo ecológico con 38 árboles

### Configuración evaluada

Se evaluó un Random Forest con 111 variables por árbol y ajuste de hiperparámetros con 50 pruebas. La configuración seleccionada corresponde a 275 árboles en el bosque, profundidad máxima de 16 y seis muestras mínimas por hoja, con balanceo de clases. La validación se realizó con tres pliegues espaciales contiguos por coordenada norte, con 13, 13 y 12 árboles por pliegue.

### Métricas principales

| Modelo | Validación cruzada | Prueba en zona desconocida para el modelo | Entrenamiento con 38 árboles |
|---|---|---|---|
| Random Forest ajustado | 0,705 en macro F1 con variación de 0,109 | 0,580 con precisión por clase de 1,00 para dominante y 0,44 para codominante | 0,972 |
| XGBoost | 0,636 con variación de 0,178 | 0,667 | 1,000 |
| LightGBM | 0,328 con variación de 0,069 | 0,400 | 0,283 |
| PointNet para grupo | 0,567 con variación de 0,044 | 0,621 | 0,696 |

> Con la rama `feat/holdout-all-models` del 10 al 11 de septiembre de 2026 la prueba en zona desconocida y el entrenamiento con 38 se ejecutan de forma automática para todos los modelos. La zona reservada es la misma para cada modelo con 26 para entrenamiento y 12 para prueba.

La validación cruzada promedia los tres pliegues. Los valores por pliegue son 0,690, 0,845 y 0,580 para el pliegue norte, que concentra ocho árboles dominantes y cuatro codominantes. Esa variabilidad explica la diferencia entre el promedio de 0,705 y el resultado de 0,580 en la zona norte, que es la más exigente.

La prueba en zona norte utiliza 26 árboles para entrenar y 12 para evaluar, sin mezcla entre zonas. El entrenamiento con los 38 árboles alcanza 0,972, un valor alto que indica buen ajuste a los datos vistos, pero que no refleja la generalización a zonas nuevas. Por eso el valor de referencia para la toma de decisiones es el de la zona norte.

![Matriz de confusión para grupo ecológico](assets/confusion_grupo.png)
*Matriz de confusión normalizada para grupo ecológico. Cada celda indica la proporción de árboles asignados a cada categoría. La diagonal muestra los aciertos. La matriz agregada de validación cruzada es 14 aciertos para dominante, 9 errores hacia codominante, 2 errores hacia dominante y 13 aciertos para codominante.*

## Especie con cinco clases

La clasificación en cinco especies parte de una distribución de 22, 9, 5, 1 y 1 árboles por especie. Dos especies cuentan con un solo ejemplar, por lo que no pueden evaluarse de forma confiable.

| Modelo | Validación cruzada | Prueba en zona desconocida para el modelo | Entrenamiento con 38 |
|---|---|---|---|
| Random Forest con 425 árboles y profundidad 14 | 0,544 con variación de 0,059 | 0,611 sin las dos especies con un ejemplar | 0,985 |
| XGBoost | 0,524 con variación de 0,090 | 0,647 sin las dos especies con un ejemplar | 0,733 |
| LightGBM | 0,226 con variación de 0,049 | 0,267 sin las dos especies con un ejemplar | 0,077 |
| PointNet para especie | 0,137 con variación de 0,014 | 0,160 | 0,530 |

El análisis de factibilidad indica que se requieren al menos 58 árboles, con un mínimo de diez por especie prioritaria, para aspirar a un desempeño estable por encima de 0,60 en macro F1, que es el umbral acordado en la planificación. La página de [factibilidad HU8](08_model/HU8_factibilidad.md) detalla el plan de muestreo.

## Aporte de la información RGB

La integración de información de color se evaluó con un esquema de ablación simple, con y sin variables RGB, sobre cinco pliegues estratificados. El resultado directo mostró 0,69 sin RGB y 0,68 con RGB. El análisis posterior con explicabilidad mostró señal local del color (dos puntos por saturación media, primera en SHAP), pero sin ganancia neta en validación cruzada (−1,48 puntos con 38 muestras y 111 características). Decisión registrada: RGB rechazado, porque no llega al umbral de +2,0 puntos que la planificación exigía para incorporarlo.

## Errores y patrones espaciales

El análisis de errores busca responder dónde se equivoca el modelo y por qué.

* **Falsos positivos y falsos negativos:** cinco árboles dominantes se asignaron como codominantes en la prueba de 12 casos. No hubo codominantes asignados como dominantes. Ese patrón se repite en los cinco errores de la validación cruzada con 38 árboles.
* **Zona:** la tesela del bloque norte con coordenadas (4, 3) tuvo 67 por ciento de error con tres árboles.
* **Altura:** los errores se concentraron entre 15 y 20 metros con 62 por ciento de casos, mientras que entre 12 y 15 y por encima de 20 metros no hubo errores.
* **Densidad:** la densidad de 150 a 220 puntos por metro cuadrado concentró 44 por ciento de errores.

A nivel de especie, lapacho y quebracho se confundieron con especies del codominante en dos y un caso, respectivamente. El umbral de decisión se mantuvo en 0,5 sin calibración posterior, ya que el tamaño de muestra no permite ajustar umbrales de forma estable.

![Mapa de errores en el predio](assets/error_map.png)
*Mapa de errores en la zona de prueba. Cada punto es un árbol del conjunto de 12. Los colores distinguen aciertos y errores por tipo. La concentración en el bloque norte se observa en la agrupación superior.*

![Impacto medio por variable](assets/shap_bar.png)
*Barras con impacto medio absoluto para el grupo. La longitud indica cuánto mueve la predicción. Las tres variables con mayor impacto son saturación media, variación de intensidad y altura, en unidades originales.*

Los valores de cada característica para el modelo se resumen en `data/06_reporting/shap_grupo/shap_rank.csv` con impacto medio, `importance_comparison.csv` con importancia de Gini de Random Forest con 0,07 para saturación media y ganancia de XGBoost con 0,11, y prueba de permutación con 50 repeticiones sobre la zona desconocida con 12 árboles. La comparación por grupo con `shap_by_group.json` separa aporte estructural y RGB.

## Cómo reproducir este análisis

```bash
cd forest_lidar_pipeline
uv run python steps/08_model/generate_consolidated_report.py --results-dir data/06_reporting --output-dir data/06_reporting/consolidated_report
uv run python steps/08_model/error_analysis.py --results-dir data/06_reporting --output-dir data/06_reporting/error_analysis
uv run python steps/08_model/shap_explain.py --feature-path data/04_features/tree_features_with_rgb.parquet --fold-path data/06_reporting/fold_assignments.csv --holdout-path data/06_reporting/holdout_assignments.csv --model-path data/06_reporting/baseline_results_grupo/rf_model.joblib --output-dir data/06_reporting/shap_grupo
```

Los reportes consolidados, los GeoPackage de errores y las figuras quedan en `data/06_reporting/` y se copian a `docs/assets/` para su visualización en esta wiki.

*Esta evaluación corresponde a la primera versión del proyecto a septiembre de 2026. Futuras mejoras con más datos de campo y nuevas especies actualizarán estas métricas sin cambiar la estructura de la wiki.*
