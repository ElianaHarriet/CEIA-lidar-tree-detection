# Onboarding: tu primer día con la herramienta

> Guía para arrancar con el pipeline de detección y clasificación de árboles sin conocimientos técnicos. Hay 8 etapas: hacé la primera en 10 minutos y las demás a medida que las necesites. No hace falta saber programar para las etapas 1 a 6.

Si algo de la guía no se entiende o algo se rompe, no lo arregles solo: la sección [Cuándo pedir ayuda](#etapa-8--cuándo-pedir-ayuda) dice a quién escribirle y con qué información.

**¿Vas a un taller en vivo?** La sesión dura 75 minutos y cubre la Etapa 1, el mapa (Etapa 3), un árbol (Etapa 4), el filtro para campo (Etapa 5) y los números (Etapa 6), más el cierre con el plan de muestreo: todo en QGIS y sin terminal. Por falta de tiempo **no entran** la Etapa 2 (buscar en la wiki), la Etapa 7 (correr el pipeline) y la Etapa 8 (tabla de problemas). Esas tres las hacés después, por tu cuenta, con esta misma guía.

## Antes de empezar

**Lo que sí necesitás:**

- Una computadora con unos 10 GB de disco libres.
- Un navegador (Chrome, Firefox, Safari: cualquiera sirve).
- La dirección de la wiki: **<https://elianaharriet.github.io/CEIA-lidar-tree-detection/>**
- El repositorio clonado en tu computadora, solo si vas a correr los comandos de esta guía (las opciones de terminal de las Etapas 4 y 5, y la Etapa 7): `git clone https://github.com/ElianaHarriet/CEIA-lidar-tree-detection.git`

**Lo que NO necesitás para las etapas 1 a 6:**

- Saber programar.
- Instalar Python.
- Tener placa gráfica.
- Tener los datos originales del vuelo LiDAR.

**Cómo se lee esta guía:**

- Las etapas 1 a 6 son de **lectura y uso**: mirás resultados, no los generás. No necesitan terminal.
- La etapa 7 es de **operación**: te da los tres caminos para llegar a los resultados, del más liviano al más completo. Elegí el más chico que te sirva.
- La etapa 8 es de **referencia**: guardala para cuando la necesites.

Al final hay dos secciones extra: [qué NO hace esta herramienta](#qué-no-hace-esta-herramienta), que es lo que hay que tener en cuenta antes de usar los resultados, y [para qué sirve tu trabajo de campo](#para-qué-sirve-tu-trabajo-de-campo), que es el pedido concreto que le falta al modelo.

---

## Etapa 1 — Saber qué hace la herramienta (10 min)

Antes de tocar un archivo, conviene tener una idea de qué está mirando esta herramienta. Siete ideas, con su equivalente cotidiano:

| Lo que pasa en el bosque | Cómo lo llama la herramienta | Qué es |
|---|---|---|
| El dron dispara un láser y mide el tiempo del rebote | **LiDAR** | Un escáner que mide a qué distancia está cada cosa. Como un sonar, pero con luz en vez de sonido. |
| El scanner devuelve 131 millones de puntos sueltos | **Nube de puntos** | No es una foto: es una lista enorme de puntos, cada uno con posición y color. Como una lluvia de puntos de colores con la que se dibuja la forma del bosque. |
| El vuelo se corta en 54 cuadraditos | **Teselas** | Se procesa el bosque por partes, como trocear una pizza en porciones para no trabar la máquina. |
| Separar cada copa una por una | **Segmentación** | El paso que le dibuja un círculo alrededor de cada árbol, como si lo marcaras con témpera en el campo. |
| Separar el suelo de la vegetación | **Clasificación** | Distinguir "esto es suelo" de "esto es árbol". |
| Un alumno que vio 38 árboles ya resueltos | **El modelo** | La IA no aprendió reglas: aprendió de 38 ejemplos. Por eso es honesta y por eso falla con lo que no se le mostró. |
| La respuesta del alumno, con su margen de duda | **La predicción** | No dice "es quebracho", dice "70 % dominante / 30 % codominante". |

Y una más, la que engloba a todas: el **pipeline** es una receta con 57 etapas. Si un paso falla, no se tira todo: se retoma desde ese paso.

## Etapa 2 — Abrir la wiki y buscar (5 min)

Entrá a <https://elianaharriet.github.io/CEIA-lidar-tree-detection/>. Simplemente poné una palabra a la izquierda y filtrá. Es la forma más rápida de encontrar lo que necesitás.

| Si buscás... | Andá a |
|---|---|
| Qué hace la herramienta, en un párrafo | [Inicio](index.md) |
| Cómo se instala y se ejecuta | [Guía rápida](quickstart.md) |
| Cómo se explicaría el proceso a alguien de tu equipo | [Pipeline en siete etapas](pipeline.md) |
| Qué significan los números (0,705, 0,580) | [Resultados](resultados.md) |
| Qué archivos podés abrir y con qué programa | [Entregables](entregables.md) |
| Cómo se usa cada script y el proyecto QGIS | [Herramientas](herramientas) |
| Qué significa una palabra técnica | [Glosario](glosario.md) |
| Cómo correr el pipeline en el día a día | [Operación](operacion.md) |

## Etapa 3 — Abrir el mapa del bosque (20 min)

Este es el resultado principal: los 2.442 árboles detectados, clasificados y con coordenadas, sobre el fondo del bosque.

**Paso 1 — Instalá QGIS** (gratis, una sola vez).

- Buscá "QGIS" y descargá la versión **3.44 o superior**.
- Es un programa de mapas, parecido a Google Maps pero para trabajar con archivos propios. Pesa bastante: dejalo descargar con calma.

**Paso 2 — Abrí el proyecto de mapa.**

- Entrá a la carpeta `herramientas/qgis/` del proyecto.
- Abrí el archivo **`INTA_Bosque_Yuto.qgs`**.
  - En Mac: doble clic. Si no se abre solo, botón derecho → *Abrir con* → QGIS.
  - En Windows o Linux: doble clic también, o *Abrir con* → QGIS.
- Importante: abrí el `.qgs`, **no** el `.qgz`. Los dos son lo mismo, pero el `.qgz` guarda las rutas de los archivos y deja de funcionar si lo movés de carpeta.

**Paso 3 — Esto es lo que tenés que ver.**

Si todo salió bien, el lienzo se ve así: el bosque entero desde arriba, con un punto por árbol. Los verdes son del grupo dominante, los naranjas del codominante, y el fondo es la imagen del vuelo.

![Mapa del bosque de Yuto con los 2.442 árboles clasificados por grupo ecológico](assets/mapa_qgis_general.jpg)
*Área completa con la que se entrenó al modelo. Cada punto es un árbol detectado por el láser y clasificado por el modelo. Las líneas finas grises son las 54 teselas en que se procesó el vuelo; el fondo verde es el bosque visto desde el dron.*

Si el mapa sale blanco o muy alejado:

- Clic derecho sobre la capa `species_predictions` → **Zoom to Layer**. El proyecto ya sabe dónde está el predio; a veces hay que recordárselo.

**Paso 4 — Si te avisa "Invalid Data Source".**

- Significa que falta una de las capas. Tiene dos causas posibles: moviste la carpeta, o el pipeline no se corrió en esta copia. En el segundo caso, ver [Etapa 7](#etapa-7--correr-el-pipeline-en-tu-máquina) o pedile los resultados a quien mantiene el proyecto.

**Paso 5 — Reconocé las capas.**

El panel de la izquierda lista 5 capas, de arriba hacia abajo. El orden importa: la imagen de fondo va abajo porque si queda arriba tapa los puntos.

| # | Capa | Qué vas a ver | ¿Viene con el proyecto? |
|---|---|---|---|
| 1 | `species_predictions` | Los 2.442 árboles: **verde** = dominante, **naranja** = codominante | No: necesita el pipeline |
| 2 | `trees` | Puntos tenues de referencia, uno por ápice | No: necesita el pipeline |
| 3 | `tiles` | El bosque cuadriculado en 54 teselas, en gris | No: necesita el pipeline |
| 4 | `copas` | Contorno amarillo de las 47 copas medidas en campo | Sí |
| 5 | `orthoimage` | El fondo RGB del bosque | Sí |

Si las capas 1 a 3 avisan que no se pueden cargar, el mapa abre igual pero sin los puntos de clasificación: eso es normal hasta que se corra el pipeline.

**Paso 6 — Acercate un poco.**

Con el zoom, el fondo se vuelve el detalle del dosel y los contornos amarillos se ven uno por uno. Cada contorno amarillo es una copa que alguien midió en el campo; los puntos de color que están dentro son los árboles que el modelo detectó.

![Detalle del bosque con las copas medidas en campo y los árboles clasificados](assets/mapa_qgis_detalle.jpg)
*Detalle. Los contornos amarillos son las 47 copas del relevamiento aéreo; los puntos de color son los árboles que el pipeline detectó y clasificó. Donde se superponen, el modelo encontró el mismo árbol que midieron a mano.*

**Paso 7 — Jugá un poco antes de seguir.**

- Acercá y alejá con la rueda del mouse.
- Desactivá y activá capas desde la casilla para ver qué aporta cada una.
- Usá la herramienta de identificar (ícono de flecha con signo de interrogación) para hacer clic en un punto: se abre una ventanita con los datos del árbol. Eso es la [Etapa 4](#etapa-4--leer-un-árbol-puntual-10-min).

## Etapa 4 — Leer un árbol puntual (10 min)

Tocá un punto del mapa con la herramienta de identificar. Se abre una ficha con estos campos:

![Ficha de atributos de un árbol con los valores del pipeline](assets/ficha_arbol_esquema.png)
*Así se ve la ficha. Los valores son reales, del árbol número 3 del predio de Yuto: mide 9,51 m de altura, el láser lo tocó en 681 puntos y el modelo lo clasificó como codominante con 86 % de confianza.*

| Campo | Qué significa | Cómo lo leés |
|---|---|---|
| `treeID` | El número que identifica al árbol. Es su nombre interno y no cambia entre corridas. | Anotalo si vas a ir a campo a buscarlo |
| `height_m` | Altura sobre el suelo, en metros | Un árbol de 18 m es un árbol grande del dosel |
| `n_points` | Cuántos puntos del láser lo tocaron | Un número bajo significa "copa chica o difícil de medir" |
| `predicted_species` | El grupo que le asignó el modelo: **Dominante** o **Codominante** | Dominante = quebracho colorado o lapacho (sobresalen del dosel). Codominante = quebracho blanco, cebil y guayacán |
| `prob_Dominante` | Confianza de que sea dominante, de 0 a 1 | Leelo como un termómetro |
| `prob_Codominante` | Confianza de que sea codominante | Siempre suma 1 con el anterior |

**Cómo leer la confianza.** No es un porcentaje de aciertos: es cuánto se la cree el modelo. La forma intuitiva es "de 100 árboles parecidos a este, el modelo habría puesto unos 70 como dominante". Ojo: el modelo se entrenó con 38 árboles, así que la confianza es orientativa, no una medida exacta. Si dice 0,50 / 0,50, el modelo no sabe.

**Regla práctica para decidir:**

- Confianza **mayor a 0,70** → usalo. Es el mismo umbral que usa el proyecto para filtrar los árboles seguros.
- Confianza **entre 0,50 y 0,70** → anotalo como "a verificar en campo".
- Confianza **menor a 0,50** (empate o más) → el modelo no vio nada parecido; no lo uses para decidir.

**Si preferís consultarlo desde la terminal** (mismo resultado, más texto):

```bash
uv run --with pandas --with geopandas --with pyarrow \
  python herramientas/scripts/inspect_tree.py --tree-id 3
```

## Etapa 5 — Sacar material para campo (20 min)

La necesidad más común: "necesito una lista de N árboles con ciertas características, en cierta zona, para ir a verificarlos".

**Opción A — dentro de QGIS** (sin terminal).

1. Abrí la capa `species_predictions`.
2. Menú *Capa → Abrir la tabla de atributos*.
3. Activá el ícono de filtrar (embudo) y escribí la condición. Ejemplos:
   - `"prob_Dominante" > 0.7` → solo los dominantes con confianza alta.
   - `"height_m" > 15 AND "prob_Codominante" > 0.7` → codominantes altos y seguros.
4. Con los filtrados, botón derecho sobre la capa → *Guardar como → GeoPackage* para llevártelo.

**Opción B — con los scripts** (si querés automatizar o repetirlo).

```bash
# Lista de árboles codominantes, confianza alta, de más de 10 m de alto
uv run --with geopandas python herramientas/scripts/filter_trees.py \
  --grupo Codominante --min-prob 0.7 --min-height 10 --output marca.gpkg

# Recorte de una zona, como una "ventana" sobre el mapa
uv run --with geopandas python herramientas/scripts/export_subset.py \
  --bbox "4444228,7514370,4445029,7515033" --output subset.gpkg
```

Los scripts nunca pisan un archivo existente sin que se lo pidas (`--overwrite`), así que es seguro probar.

## Etapa 6 — Leer los números sin engañarte (15 min)

Cuando alguien te diga "el modelo acierta el 70 %" o "el 97 %", fijate cuál de estos tres números es. No son intercambiables.

| Número | Qué mide realmente | Sirve para |
|---|---|---|
| **0,705** ("7 de cada 10") | Promedio de 3 zonas del predio. Cada zona se evaluó con un modelo que no la había visto. | Referencia general |
| **0,580** ("6 de cada 10") | Una zona nueva, al norte, con 12 árboles. | **Decisiones. Es el número de referencia** |
| **0,972** o 100 % | El modelo aplicado a los mismos 38 árboles con los que se entrenó. | Nada. Es memoria, no desempeño |

**Dos advertencias que siempre van juntas:**

- Con 12 árboles, **un solo error mueve el resultado 8 puntos**. Por eso 0,580 no es una medición firme: sirve para confirmar que el modelo funciona en un lugar que nunca vio, no para afirmar una precisión exacta.
- Se evaluaron **38 de los 48 árboles del inventario**. Los 10 que quedaron afuera son los más bajos y finos del predio, que son justamente los más difíciles. El número reportado es por lo tanto una **cota favorable**, no una medición del predio entero.

**Y sobre la especie:** la versión que intenta distinguir las 5 especies por separado todavía no es confiable (0,544 con dos especies de un solo ejemplar). Necesita un mínimo estimado de 58 árboles bien repartidos. Para trabajo de campo, usá el nivel de **grupo ecológico**.

**Estos números son valores de referencia, no marcas sagradas.** Son los de la corrida con la que se construyó esta versión, sobre un entorno con las versiones de librerías fijadas. Si vos corrés el pipeline en tu máquina, el número puede moverse un poco. Por eso hay tolerancias:

| Métrica | Tolerancia | Por qué es distinta de la de los otros |
|---|---|---|
| Cantidad de árboles | Exacta (0) | La segmentación es determinista: con las mismas librerías da el mismo número |
| Grupo ecológico | ±0,01 | El modelo usa semillas fijas; con el entorno fijado sale idéntico |
| Especie (borrador) | ±0,02 | El ajuste de hiperparámetros es más sensible al azar |
| Modelo 3D (PointNet++) | ±0,02 | Entrena sobre GPU y depende del hardware |

Un desvío chico es normal. Uno grande significa otra cosa: revisar la versión de las librerías, el archivo LiDAR o las semillas. El comando que hace esa cuenta está en la [Etapa 7](#etapa-7--correr-el-pipeline-en-tu-máquina).

**Un caso que conviene conocer.** Los números de grupo y de especie que se publican (0,705 y 0,544) salen de una tabla de configuración que está en `forest_lidar_pipeline/params.yaml`, con los valores que encontró el ajuste de hiperparámetros. Si vos corrés el pipeline, tu corrida da esos mismos números siempre que no cambies la tabla. Si cambiás la tabla a propósito, cambian también los resultados: eso es lo que se supone que pase, y por eso el comando de verificación te avisa cuando un número se mueve. El detalle está en `herramientas/referencia_metricas.json`.

Detalle completo en la página de [Resultados](resultados.md).

## Qué NO hace esta herramienta

Antes de usar los resultados, conviene saber dónde están los límites. Ninguno es un error: son decisiones que se tomaron con la información disponible y están documentadas.

| Lo que **no** hace | Qué hace en su lugar | Por qué |
|---|---|---|
| **No clasifica por familia botánica** | Clasifica en **grupo ecológico**: dominante o codominante | El proyecto pedía hasta 6 categorías, pero con 38 árboles esas clases quedan vacías. El grupo funciona; la familia todavía no. **Antes de usarlo en inventarios oficiales, hay que validar con INTA que el grupo cubre las decisiones que se toman.** |
| **No cuenta los árboles chicos** | Solo cuenta árboles de más de 3 m de altura y con más de 10 m² de copa | Los umbrales apuntan a árboles maduros del dosel. Los arbolitos y el renoval quedan afuera. |
| **No distingue las 5 especies** | Hay una versión de especie, pero es un **borrador** | Dos de las cinco especies tienen un solo ejemplar etiquetado. No se puede evaluar con un ejemplo. |
| **No tiene ortomosaico fotogramétrico** | El fondo del mapa es una imagen RGB construida desde el propio láser | El vuelo no tiene fotos georreferenciadas. La imagen no corrige la geometría de cámara y tiene 26 % de celdas transparentes, que son claros de dosel reales y no datos faltantes. |
| **No se usa solo** | Es un apoyo para el criterio de campo | La herramienta propone, la persona con el árbol delante decide. El plan de trabajo asume revisión humana. |
| **El modelo 3D (PointNet++) no aporta** | Se sigue con el modelo de tabla, que es más simple y más preciso | Da 0,567 en grupo y 0,137 en especie, contra 0,705 y 0,544 del modelo de tabla. Es experimental y no cambia las decisiones. |

En una frase: **la herramienta cuenta árboles grandes y los separa en dos grupos con una confianza del 60-70 %. Todo lo demás todavía está en borrador.**

## Etapa 7 — Correr el pipeline en tu máquina

> **Esta etapa es la única técnica de la guía.** Las etapas 1 a 6 no la necesitan: se puede usar la herramienta entera sin entrar nunca en la terminal. Llegá acá si querés generar los resultados vos, no solo mirarlos.

### Primero: elegí qué necesitás

Hay tres caminos y no son intercambiables. Elegí el más chico que te sirva.

| Camino | Para qué | Qué te hace falta | Cuánto tarda |
|---|---|---|---|
| **A. Solo mirar** | Ver el mapa, consultar un árbol | El zip de entregables | 5 minutos |
| **B. Regenerar en tu máquina** | Recalcular los resultados, cambiar parámetros, llevarlo a otro sitio | El proyecto clonado + el vuelo LiDAR de 4,2 GB | 30 a 90 minutos |
| **C. Compartir resultados** | Que varias máquinas de tu institución usen los mismos resultados | Lo del camino B + **tu propio** almacenamiento | 30 a 90 minutos + configuración |

### Camino A — Solo mirar los resultados

El camino más simple, y el recomendado si lo que querés es consultar el bosque.

1. Pedile a quien mantiene el proyecto el archivo **`entregables_INTA_Yuto.zip`** (2,4 MB; 4,1 MB sin comprimir). Sale de este comando, que se puede correr en cualquier máquina que ya tenga los resultados calculados:

   ```bash
   uv run python herramientas/scripts/empaquetar_entregables.py
   ```

2. Descomprimilo en una carpeta cualquiera.
3. Abrí QGIS y el archivo `herramientas/qgis/INTA_Bosque_Yuto.qgs` que quedó adentro.
4. Listo. Tenés el mapa, la tabla resumen, el reporte de errores y los gráficos de importancia.

El zip trae un `README.txt` con todo esto escrito para quien no es técnico. No hace falta cuenta de GitHub, ni credenciales, ni internet.

### Camino B — Regenerar los resultados en tu máquina

Este camino recalcula todo desde el vuelo crudo, en tu equipo. **No hace falta ningún servidor ni ninguna credencial**: el pipeline escribe todo en tu disco.

> **¿Estás en Windows, con el Símbolo del sistema?** Los comandos de este camino son para macOS o Linux. En Windows se hace lo mismo con dos archivos que vienen en el repositorio: seguí [Windows desde cero](windows.md), que instala todo con `setup.cmd` y corre el pipeline con `correr.cmd`.

```bash
# 1. Copiar la carpeta del proyecto desde GitHub
git clone https://github.com/ElianaHarriet/CEIA-lidar-tree-detection.git
cd CEIA-lidar-tree-detection/forest_lidar_pipeline

# 2. Instalar el gestor de librerías (una sola vez por máquina)
curl -LsSf https://astral.sh/uv/install.sh | sh

# 3. Bajar las librerías del proyecto
uv sync --all-groups
```

**Ahora el paso que sí falta: el vuelo LiDAR.** No viene con el proyecto, porque son 4,2 GB de datos crudos que son de la institución.

| Qué | Cómo se llama | Tamaño |
|---|---|---|
| El vuelo | `IA_LIDAR_Data_001.las` | 4,2 GB (131.301.786 puntos) |
| Dónde va | `forest_lidar_pipeline/data/01_raw/` | — |
| De dónde sale | Lo tiene la institución; hay que pedirlo por el canal que corresponda | — |

**Verificá que sea el correcto antes de correr 90 minutos:**

```bash
ls -lh data/01_raw/IA_LIDAR_Data_001.las
# tiene que decir 4.2G

uv run --with "laspy[lazrs]" python -c "
import laspy
print(laspy.read('data/01_raw/IA_LIDAR_Data_001.las').header.point_count)
"
# tiene que decir 131301786
```

**Si corrés el pipeline sin el vuelo, la primera etapa falla** con `No input files found in data/01_raw` y no se arregla hasta que el archivo esté en su lugar.

Con el vuelo en su sitio:

```bash
uv run dvc repro
```

El comando ejecuta las 57 etapas del pipeline en orden y solo rehace lo que falta o cambió. Si ya está todo calculado, responde `Everything is up to date` y no toca nada.

**No hay etapas escondidas.** Toda la configuración de los modelos está en un solo archivo (`forest_lidar_pipeline/params.yaml`) y todo lo que produce el pipeline se puede regenerar desde el vuelo crudo. Antes había etapas congeladas cuyos resultados vivían en el almacenamiento de otra persona, y eso frenaba la corrida en una máquina nueva: ya no.

**La única excepción es el modelo 3D (PointNet++).** Esa etapa está congelada porque se entrena con placa gráfica, en el cluster de la universidad, y una corrida local sin GPU no puede reproducirla. Los resultados reales ya vienen en el repositorio: al clonar están en `data/06_reporting/pointnet_results/` y no hay nada que bajar (`uv run dvc status` los muestra al día). Solo en un clon viejo que no los tenga haría falta `uv run dvc pull data/06_reporting/pointnet_results` con un remoto DVC configurado.

Si aun así faltan, el pipeline sigue igual: esas etapas quedan con un marcador de posición y el resto de los resultados es completo.

**Qué esperar:**

- Entre 30 y 90 minutos en una corrida normal, según la máquina.
- La terminal muestra el avance etapa por etapa. Los primeros reportes aparecen antes de que termine todo.
- Si se interrumpe, relanzá el mismo comando: continúa desde donde se cortó.
- Necesitás unos 8 GB de memoria libre y 10 GB de disco.

**Si querés empezar de cero**, hay un comando que borra todo lo generado y conserva las dos entradas (el vuelo y las etiquetas de campo):

```bash
cd forest_lidar_pipeline
make clean
uv run dvc repro
```

Es la forma de comprobar que el pipeline se puede rehacer entero sin heredar nada de una corrida anterior.

**Cómo saber que salió bien:** hay un comando que lo dice.

```bash
# desde la raíz del repositorio (el comando anterior quedó en forest_lidar_pipeline/)
cd ..
uv run python herramientas/scripts/verificar_reproducibilidad.py
```

Compara los resultados de tu corrida contra los valores de referencia del proyecto y te dice, métrica por métrica, si coincide:

```text
Metrica                          Referencia   Tu corrida   Diferencia  Estado
arboles_detectados                 2442.000     2442.000       0.0000  OK
grupo_cv_macro_f1                     0.705        0.705       0.0004  OK
grupo_holdout_macro_f1                0.580        0.580       0.0004  OK
```

Si algo se sale de la tolerancia, el comando sale con código 1 y te lista las tres cosas que hay que revisar: que la instalación se haya hecho con `uv sync --all-groups` (las versiones tienen que ser las del `uv.lock`), que el vuelo LiDAR sea el mismo, y que las semillas sigan en 42.

**Un detalle que explica casi todos los desvíos:** las librerías se instalan en las versiones exactas que fija `uv.lock`. Si las instalás con `pip install` o actualizás alguna, el resultado puede moverse. `uv sync --all-groups` es lo que garantiza que tu corrida sea comparable.

Los valores de referencia, con su tolerancia y el motivo de cada tolerancia, están en `herramientas/referencia_metricas.json`.

**Un aviso sobre macOS:** la etapa que filtra el ruido necesita PDAL, y el PDAL que se usa es el del sistema (Homebrew), no uno dentro del proyecto. Si en algún momento actualizás Homebrew, se puede romper la cadena de librerías nativas y el pipeline se detiene con un `ImportError` que habla de `libx265` o `libheif`. No es un problema del proyecto ni de los datos: se arregla con

```bash
brew reinstall libheif
```

Homebrew reinstala también las librerías que dependen de esa (PDAL y GDAL). Después, `uv run dvc repro` sigue donde se había cortado. En Linux el problema es el mismo pero la reparación se hace con el gestor de paquetes de la distribución.

### Camino C — Compartir resultados entre máquinas

DVC (el sistema que versiona los datos y los resultados) usa un **almacenamiento remoto** para que varias máquinas usen los mismos archivos. Ese almacenamiento es **de cada institución**: el que viene configurado en el repositorio pertenece al equipo que lo desarrolló y no va a funcionar para ustedes.

Si vas a compartir resultados entre las máquinas de tu institución, configurá **tu propio** remoto. Es un paso, y solo se hace una vez por máquina.

```bash
cd forest_lidar_pipeline

# 1. Ver qué remoto viene en el repositorio (no es el tuyo)
uv run dvc remote list

# 2. Poner el tuyo, solo en esta máquina.
#    Con --local no se toca el archivo del repositorio: queda en tu equipo.
uv run dvc remote add --local -d storage s3://mi-bucket/mi-ruta
#    ...o un disco compartido de la institución:
uv run dvc remote add --local -d storage /mnt/nas/insta/lidar

# 3. Si es S3, las credenciales (una línea por clave)
uv run dvc remote modify --local storage access_key_id <TU_ACCESS_KEY>
uv run dvc remote modify --local storage secret_access_key <TU_SECRET_KEY>

# 4. Subir y bajar los resultados
uv run dvc push      # subir lo que tenés
uv run dvc pull      # bajar lo que tienen las otras máquinas
```

Tres cosas que conviene tener claras:

- **Con `--local` no tocás el repositorio.** Todo queda en `forest_lidar_pipeline/.dvc/config.local`, que es un archivo personal de tu máquina y no se versiona. Así el remoto del equipo original queda intacto y el tuyo manda.
- **`dvc repro` nunca necesita el remoto.** El pipeline calcula y guarda todo en tu disco; el remoto solo interviene en `push` y `pull`. Por eso el camino B funciona entero sin configurar nada.
- **Un remoto en un disco compartido** (un NAS, por ejemplo) es más simple que S3 y no necesita credenciales. Sirve igual.

Si después querés cambiar de almacenamiento, `uv run dvc remote list` te muestra el que está activo.

Los detalles de mantenimiento y las incidencias frecuentes están en [Operación](operacion.md). La instalación paso a paso, con la explicación de cada comando, está en la [Guía rápida](quickstart.md).

## Etapa 8 — Cuándo pedir ayuda

| Si pasa esto... | Quiere decir... | Qué hacer |
|---|---|---|
| El mapa en QGIS abre blanco | QGIS no aplicó el encuadre del proyecto | Clic derecho en `species_predictions` → *Zoom to Layer* |
| "Invalid Data Source" | El pipeline no se corrió en esta copia, o moviste la carpeta | Ver [Etapa 7](#etapa-7--correr-el-pipeline-en-tu-máquina) |
| "El archivo es de QGIS 3.28" | Abriste una copia vieja | Cerrá y abrí el `.qgs` de `herramientas/qgis/` |
| Un árbol con confianza 0,50 / 0,50 | El modelo no vio un caso parecido | No lo uses para decidir; anotalo como "a verificar" |
| El pipeline se corta a la mitad | Cortina de luz, cierre de sesión o un archivo faltante | Relanzá `uv run dvc repro`. Si insiste, `uv run dvc checkout tiling` |
| `uv: command not found` | El instalador no quedó en el PATH | `export PATH="$HOME/.local/bin:$PATH"` |
| `CUDA not available` | No hay placa gráfica. No es un error | Dejalo así; la etapa PointNet es experimental y opcional |
| `dvc push` o `dvc pull` falla con `401` o `AccessDenied` | El remoto activo es el del proyecto original, no el tuyo | Configurá el tuyo con `dvc remote add --local`, ver el [Camino C](#etapa-7--correr-el-pipeline-en-tu-máquina) |
| `dvc push` no sube nada | Estás en un remoto que no es el que creías | `uv run dvc remote list` muestra el activo |
| `ImportError: dlopen(...libpdalpython...): Library not loaded: .../libx265...dylib` | Se rompió la cadena de librerías nativas de PDAL, que en macOS viene de Homebrew | `brew reinstall libheif`. Ver la nota de abajo |

**A quién escribirle** y qué adjuntar:

- **Computadora, instalación, comandos**: a quien mantiene el [repositorio](https://github.com/ElianaHarriet/CEIA-lidar-tree-detection). Adjuntá el mensaje de error completo y el comando que ejecutaste.
- **Acceso al vuelo LiDAR o al almacenamiento de la institución**: a quien administre los datos de INTA Yuto. Es un tema de la institución, no del proyecto.
- **Resultados que no cierran, árboles que faltan, dudas de campo**: a alguien del equipo de INTA Yuto. Adjuntá el `treeID` y la coordenada del árbol en cuestión.
- **Dudas conceptuales** (qué es una predicción, qué significa un F1): la [bitácora técnica](README.md) y el [glosario](glosario.md). Casi todo está ahí.

---

## Checklist del día 1

- [ ] Abrí la wiki y probé el buscador con la palabra "copa".
- [ ] Abrí el mapa del bosque en QGIS y distinguí las 5 capas.
- [ ] Hice zoom a una capa y entendí qué aporta cada una.
- [ ] Consulté un árbol con la herramienta de identificar y leí su confianza.
- [ ] Armé un filtro con las condiciones que necesito para ir a campo.
- [ ] Sé cuál es el número de referencia (0,580) y por qué no uso el 0,972.
- [ ] Sé a quién le pregunto y qué le adjunto.

## Glosario exprés

| Palabra | Qué significa | Analogía |
|---|---|---|
| **Pipeline** | La receta completa, de principio a fin | Un recorrido con paradas conocidas: si te bajás en la parada 20, seguís desde ahí |
| **Etapa / stage** | Un paso del pipeline, con entradas y salidas | Una parada del recorrido |
| **Tesela / tile** | Pedazo del vuelo que se procesa por separado | Una porción de pizza |
| **Nube de puntos** | La lista de puntos 3D que devuelve el sensor | Una lluvia de puntos de colores |
| **Ápice** | El punto más alto de la copa | El techo de la casa |
| **Copa / crown** | El volumen de hojas y ramas de un árbol | El pararrayos del árbol |
| **Dosel / canopee** | La capa alta del bosque | El techo del bosque |
| **Segmentación** | Separar cada copa una por una | Marcar cada árbol con témpera |
| **DTM** | La superficie del suelo, sin los árboles | El campo pelado |
| **DSM** | La superficie con todo lo que hay arriba | El campo con la nieve |
| **CHM** | La diferencia entre los dos: la altura del bosque | El manto de nieve acumulado sobre el campo |
| **Modelo** | La IA entrenada con los árboles etiquetados | Un alumno que vio 38 exámenes resueltos |
| **Predicción** | Lo que el modelo responde | La respuesta del alumno |
| **Confianza / probabilidad** | Cuánto duda el modelo de su respuesta | Un termómetro: marca 0,70 cuando está bastante seguro |
| **Validación cruzada** | Probar con modelos que no vieron cada zona | Ensayar con parciales que el alumno no vio |
| **Grupo ecológico** | La clasificación en dos: dominante y codominante | Ordenar canarios en "grandes" y "chicos" |
| **GeoPackage (.gpkg)** | Tabla de datos con mapa, la forma más cómoda de mirar los resultados | Una planilla de Excel donde cada fila tiene coordenadas |
| **LAZ** | Archivo con la forma 3D de cada árbol | Una maqueta de cada árbol, para verla girando en 3D |
| **EPSG:5346** | El sistema de coordenadas del predio | El huso horario: si no decís cuál, el reloj queda mal |
| **DVC** | El cuaderno que anota qué pasos ya están hechos, y los archivos de cada paso | La lista del post-it de una receta, para no repetir lo ya cocinado |
| **Remoto DVC** | El almacén donde DVC guarda los archivos grandes para compartirlos | La despensa del laboratorio: cada institución tiene la suya |
| **`uv`** | El gestor que instala las librerías aisladas del sistema | El mozo que trae los ingredientes y los guarda aparte |

El detalle completo de cada término está en el [glosario técnico](glosario.md).

## Para qué sirve tu trabajo de campo

Si llegaste hasta acá y tu rol es el de campo, hay una tarea concreta que está esperando. **El modelo no puede clasificar especies porque no tiene suficientes ejemplos.** No es un problema del modelo: es un problema de datos, y se resuelve con trabajo de campo.

**Dónde está el cuello de botella.** Hay 38 árboles etiquetados, y están muy desbalanceados:

| Especie | Nombre común | Etiquetados hoy | Conviene llegar a |
|---|---|---|---|
| SCLO | Quebracho colorado | 22 | 22 (ya está) |
| CAPA | Guayacán | 9 | 9 (justo) |
| ASQU | Quebracho blanco | 5 | 5 (justo) |
| HAIM | Lapacho rosado | **1** | **11** |
| ANCO | Cebil | **1** | **11** |
| | **Total** | **38** | **58** |

Con una especie que tiene un solo ejemplo no hay forma de saber si el modelo funciona. Por eso la clasificación por especie hoy es un borrador y no se puede entregar.

**El pedido concreto: 20 árboles más**, repartidos así:

- **10 de lapacho rosado (HAIM)** — el que más falta: hoy tiene un solo ejemplar.
- **10 de cebil (ANCO)** — el otro que tiene un solo ejemplar.

**Por qué 20 y por qué esas proporciones.** La evaluación divide el predio en 3 zonas contiguas. Con 5 especies y 3 zonas, hace falta al menos 10 ejemplos de cada especie prioritaria para que en cada zona haya 3 o 4 casos y el resultado deje de depender del azar. Por eso el pedido va entero a las dos especies que hoy tienen un solo ejemplar: con 10 más cada una llegan a 11, el total pasa de 38 a 58 y queda margen para una prueba en una zona aparte.

**Cómo puede ser útil un árbol etiquetado.** Con que tenga tres cosas:

1. **Un punto georreferenciado** de la posición.
2. **La especie** (el nombre, o el código de la tabla de arriba).
3. **Estar dentro del vuelo**, o sea que el láser lo haya tocado. La herramienta cruza el dato de campo con la nube con una tolerancia de 7 metros: un árbol a 20 metros del vuelo no se puede vincular y no aporta.

**Un pedido más barato y también útil:** los 10 árboles que quedaron fuera de la evaluación (los más bajos y finos del predio) están sin etiquetar. Etiquetarlos no mejora el modelo, pero **permite medir cuánto le cuesta a la herramienta no ver los árboles chicos**, que hoy es una limitación declarada pero no dimensionada.

**Por dónde empezar:**

1. Abrí el mapa y filtrá los árboles de la especie que te falta, en una zona que todavía no esté muy muestreada. El filtro de la [Etapa 5](#etapa-5--sacar-material-para-campo-20-min) te arma esa lista.
2. Llevá las coordenadas a campo.
3. Anotá especie y posición en el mismo formato del inventario (`Arboles.shp`).
4. Entregá el dato a quien mantiene el proyecto: con eso se reentrena el modelo y el reporte se actualiza.

**Y para ir con más eficiencia:** antes de salir a campo, mirá dónde se equivocó el modelo. La herramienta `field_disagreements.py` cruza el inventario de campo contra la predicción y te dice en qué árboles discrepan. Esos son los que más valor tienen: un ejemplo donde el modelo falló enseña más que diez donde acertó.

El detalle del plan, con los números de la evaluación, está en el [informe de factibilidad](08_model/HU8_factibilidad.md).

---

**¿Vas a dar esta inducción a otra persona?** Entonces no uses esta página: para eso está la [guía de capacitación](capacitacion.md), con la agenda de 75 minutos, las preguntas que siempre aparecen y cómo evaluar si la sesión sirvió.
