# Intermedio — DTM, DSM y CHM

Muestras de 65 por 65 celdas de dos metros con `dtm_sample.tif` con terreno desnudo, `dsm_sample.tif` con superficie y `chm_sample.tif` con `CHM = DSM - DTM` con altura de vegetación.

Abrir en QGIS con `Add Raster Layer` y estilizar con `Singleband pseudocolor` con rampa `viridis` para `CHM`.

Generado con:

```bash
gdal_calc.py -A dsm_sample.tif -B dtm_sample.tif --calc="A-B" --outfile=chm_sample.tif
```

Para datos completos ver `forest_lidar_pipeline/data/04_features/dtm/` con 54 teselas y `dsm/` con 54 y `normalized_tiles/` con 2,0 GB.
