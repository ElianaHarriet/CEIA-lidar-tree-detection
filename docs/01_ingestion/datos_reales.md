# Datos reales

> Documento de referencia para el Capítulo 2. Actualizado en septiembre de 2026 con el conjunto vinculado a 7,0 metros.

## Conjunto de trabajo

| Concepto | Planificado | Real vinculado a 7,0 metros | Nota |
|---|---|---|---|
| Sitio | 200 a 300 hectáreas en Yungas | 200 a 300 hectáreas | un sitio, una campaña LiDAR |
| Árboles georreferenciados | 120 | 120 | 48 en Arboles.shp y 47 en Copa.shp |
| Árboles vinculados | 38 esperado | 38 con 23 dominante y 15 subdominante | con 7,0 metros se recuperan 4 respecto de 5,0 metros con 34, árbol 48 con geometría nula no recuperable |
| Tamaño de vuelo | 2 a 9 gigabytes por 30 hectáreas | 4,5 gigabytes para 131 millones de puntos | archivo IA_LIDAR_Data_001.las de 4,2 gigabytes |

## Verificación

* `spatial_join.csv` con 48 filas y 38 vinculadas a 7,0 metros
* `fold_assignments.csv` con 38 filas y 13, 13 y 12 por pliegue
* `holdout_assignments.csv` con 26 para entrenamiento y 12 para prueba al norte

## Implicancias

Con 38 árboles se alcanza validación cruzada con 0,705 y prueba en zona desconocida con 0,580 para el grupo. Para especie se requiere al menos 58 árboles con diez por especie prioritaria para estabilidad por encima de 0,60.
