################################################################################
# Taller UNJu del 18 de Agosto de 2025,
# Analisis datos LIDAR MBGI Alcoba 29 de Mayo de 2025 
# Vuelo 60 metros de altura 10m/s de velocidad


################################################################################

# Instalación de paquetes
# Packages are managed by renv - run renv::restore() to install
# install.packages("lidR")
# install.packages("rgl")
# install.packages("ggplot2")
# install.packages("sf")
# install.packages("terra")
# install.packages("smoothr")

################################################################################

# Carga de paquetes
require(lidR)
require(rgl)        
require(ggplot2)
require(sf)
require(terra)
require(RCSF)

# Enable HTML widget for rgl 3D plots
options(rgl.printRglwidget = TRUE)

################################################################################

# Definición del directorio de trabajo (ajustar a tu ruta local)
setwd("~/CEIA-proyecto_final/demo")

# Crear directorio de resultados
dir.create("resultados", showWarnings = FALSE)

# Definición uso núcleos con los que trabajará lidR. 0 permite emplear todos los núcleos
set_lidr_threads(0.6)

################################################################################

# Explorando los datos
las <- readLAS("Taller UNJu.las")
summary(las)
las_check(las, print = TRUE)

################################################################################

# Filtrando datos
datos_las <- decimate_points(las, algorithm = random(density = 70))
summary(datos_las)

################################################################################

# Visualizando datos
plot(datos_las)
rglwidget()

plot(datos_las, color = "RGB", bg = "white", axis = TRUE)
rglwidget()

################################################################################

# Clasificando el suelo
datos_clasf <- classify_ground(datos_las, 
                               algorithm = csf(sloop_smooth = FALSE, class_threshold = 0.5,
                                               cloth_resolution = 1, rigidness = 3, 
                                               iterations = 500, time_step = 0.65))
las_check(datos_clasf, print = TRUE)
plot(datos_clasf, color = "Classification", pal =c("green","gray"),
     bg = "white", axis = TRUE, legend = TRUE)
rglwidget()

################################################################################

#Construyendo un DEM
DEM <- rasterize_terrain(datos_clasf, res = 1, algorithm = tin())
smooth_DEM <- terra::focal(DEM, w = matrix(1, 3, 3), min)
smooth_DEM <- terra::focal(smooth_DEM, w = matrix(1, 15, 15), mean)
plot(smooth_DEM, main = "DEM suavizado (m)", col = height.colors(50))

#Curvas de nivel
niveles <- seq(387, 402, by = 0.5)
contour(smooth_DEM, levels = niveles , add=TRUE)
curvas <- as.contour(smooth_DEM, levels = niveles)

################################################################################

# Normalizando los datos
datos_norm <- datos_clasf - smooth_DEM

# Filter out points with NA Z values (points outside the DEM)
datos_norm <- filter_poi(datos_norm, !is.na(Z))

# Fix negative values
datos_norm$Z[datos_norm$Z<0] <- 0

las_check(datos_norm, print = TRUE)

plot(datos_norm, color = "Z", bg = "white", axis = TRUE, legend = TRUE)
rglwidget()


# RGB plots don't support numeric legends - RGB values are color triplets

plot(datos_norm, color = "RGB", bg = "white", axis = TRUE)
rglwidget()



hist(datos_norm$Z, main = "Distribución de las alturas", xlab = "Alturas (m)", ylab = "Frecuencia relativa", freq = FALSE)


################################################################################

# Modelando la superficie
DSM <- rasterize_canopy(datos_clasf, res = 0.5, algorithm = p2r(subcircle = 0.5))
plot(DSM, main = "DSM (m)", col = height.colors(100))

# Modelando la altura de las copas
CHM <- rasterize_canopy(datos_norm, res = 0.5, algorithm = p2r(subcircle = 0.5))
plot(CHM, main = "CHM (m)", col = height.colors(10))
writeRaster(CHM, "./CHM.tif", datatype = "FLT4S", overwrite = TRUE)
writeVector(curvas, "./curvas_nivel.shp", overwrite = TRUE)

# Modelando niveles de interes
claros <- CHM < 2
Dosel <- CHM > 5
Arboles <- CHM > 10

plot(claros, main = "Superficie de claros")



plot(Dosel, main = "Superficie de Dosel")



plot(Arboles, main = "Superficie de Arboles")


writeRaster(claros, "claros.tiff", datatype = "FLT4S", overwrite = TRUE)
writeRaster(Dosel, "Dosel.tiff", datatype = "FLT4S", overwrite = TRUE)

Pasto <- filter_poi(datos_norm, Z < 1.5)

plot(Pasto, color = "RGB", bg = "white", axis = TRUE)
rglwidget()


hist(Pasto$Z, main = "Distribución de las alturas", xlab = "Alturas (m)", ylab = "Frecuencia relativa", freq = FALSE)


Pastar <- rasterize_canopy(Pasto, res = 0.5, algorithm = p2r(subcircle = 0.5))

plot(Pastar, main = "Pasto", col = height.colors(10))


writeLAS(Pasto, "./Pasto.las")

################################################################################

# Identificando individuos

# Definición de una función para establecer el tamaño de la ventana de búsqueda
# (ws = diámetro de ventana)

f_ws <- function(x) {2 + 0.35 * x} # El diámetro de la ventana en función de la altura.

alturas <- seq(0, 40, 5)
ws <- f_ws(alturas)

plot(alturas, ws, type = "l", ylim = c(0,20),
     xlab = "Altura (m)", 
     ylab = "Diámetro de la ventana (m)")


# Localizando las copas aplicando la ventana de búsqueda
copas <- locate_trees(datos_norm, algorithm = lmf(ws = f_ws, hmin = 3, 
                                                  shape = "circular"))

plot(CHM, main = "CHM (m)")
plot(st_geometry(copas), add = TRUE, pch = 3)


add_treetops3d(x = plot(datos_norm, color = "Z", bg = "white", axis = TRUE, 
                        legend = TRUE), ttops = copas, z = "Z")
rglwidget()
st_write(st_zm(copas, drop=T, what='ZM'), "./Copas.shp", delete_layer = TRUE)

# Segmentando las copas de la nube de puntos con algoritmo Silva (2016)
algo <- silva2016(chm = CHM, treetops = copas,
                  max_cr_factor = 0.6, exclusion = 0.75,
                  ID = "treeID")
datos_segmentados <- segment_trees(datos_norm, algorithm = algo)

# Removiendo los puntos que no fueron identificados como árbol
datos_segmentados = filter_poi(datos_segmentados, !is.na(treeID))

plot(datos_segmentados, bg = "white", size = 4,
     color = "treeID", pal = random.colors, axis = T, legend = F)
rglwidget()


# Delineando área de copa
area_copas  = crown_metrics(datos_segmentados, 
                            func = .stdtreemetrics, 
                            geom = "concave")

plot(area_copas)


print(area_copas)
st_write(area_copas, "./area_copas.shp", delete_layer = TRUE)