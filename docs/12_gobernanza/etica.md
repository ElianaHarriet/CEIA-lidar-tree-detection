# Ética y gobernanza de datos

> Documento de referencia para el Capítulo 2 de la memoria. Actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Propiedad de los datos

La titularidad de los datos LiDAR y de campo corresponde a INTA Yuto. El repositorio conserva datos crudos en `data/01_raw` con acceso restringido y versionado con DVC en DagsHub. Los resultados derivados, como `trees.gpkg` con 2442 árboles, `species_predictions.gpkg` con 2442 predicciones y reportes en `data/06_reporting`, se comparten bajo licencia `CC BY 4.0` y `MIT` para código, con permiso previo de INTA Yuto para publicación abierta, según `LICENSE` en la raíz.

## Sesgo con 38 muestras

La muestra vinculada a 7,0 metros es de 38 árboles con distribución de 22, 9, 5, 1 y 1 por especie. Dos especies con una sola muestra, lapacho y otra, no resultan aprendibles y obtienen `F1` de `0,0` en especie. El agrupamiento en dominante con 23 y subdominante con 15 mitiga el desbalance y permite una validación honesta con `holdout 26` y `12` y `validación cruzada 13, 13 y 12`.

## Consentimiento y publicación

Los resultados se publican con atribución a CEIA FIUBA e INTA Yuto y con referencia a `taller/memoria` y a esta wiki en `https://elianaharriet.github.io/CEIA-lidar-tree-detection/`. La wiki y la memoria documentan supuestos, limitaciones y métricas con `macro-F1` y `exactitud balanceada` para evitar desalineación de expectativas.

## Cumplimiento

No se requiere tratamiento de datos personales ni comité de ética adicional. El uso se limita a bosques nativos del noroeste argentino con fines de investigación y monitoreo forestal semestral, con trazabilidad completa en `dvc.yaml` con alrededor de 30 etapas y `params.yaml` con un único punto de configuración.
