# Windows desde cero (Símbolo del sistema)

> **Esta página es para quien tiene una computadora con Windows puro y una terminal `cmd.exe` sin nada instalado.** Es la misma receta que la [guía rápida](quickstart.md), escrita para el Símbolo del sistema en vez de para macOS o Linux. No hace falta WSL, ni Ubuntu, ni saber Linux: solo git, el clon y dos archivos `.cmd` que vienen en el repositorio.

Al final de esta página, el pipeline corre de punta a punta en Windows y los resultados quedan en el mismo lugar que en cualquier otra máquina.

## Antes de empezar

| Qué necesitás | Detalle |
|---|---|
| Windows 10 o 11 | Con el Símbolo del sistema (`cmd.exe`). No hace falta WSL ni ninguna distribución Linux. |
| `git` | Para clonar el repositorio. Se instala en el primer paso. |
| El vuelo LiDAR | `IA_LIDAR_Data_001.las`, 4,2 GB (131.301.786 puntos). **No viaja en el repositorio**: hay que pedirlo a la institución. |
| Espacio en disco | Unos 15 GB libres: el vuelo, el entorno de Python y las salidas del pipeline. |
| Tiempo | El setup tarda unos 10 minutos la primera vez. La primera corrida, entre 30 y 90 minutos. |

**Lo que no hace falta:** cuenta de GitHub, claves SSH, credenciales, ni tarjeta de crédito. El repositorio es público y el setup instala el resto solo.

## Instalar git

1. Bajá el instalador desde [git-scm.com/download/win](https://git-scm.com/download/win).
2. Ejecutalo y seguí con los valores por defecto (no hay que marcar nada especial).
3. Cerrá el instalador y **abrí una ventana nueva del Símbolo del sistema**: `Win + R`, escribí `cmd` y apretá Enter.

Verificá que quedó bien:

```bat
git --version
```

Tiene que responder con la versión instalada. Si dice `'git' no se reconoce como un comando interno o externo`, cerrá la ventana, abrí otra y volvé a probar: el instalador agrega git al `PATH` recién al reiniciar la ventana.

## Clonar el repositorio

Desde el Símbolo del sistema, en la carpeta donde quieras que viva el proyecto (por ejemplo `C:\Users\tu_usuario\Documents`):

```bat
git clone https://github.com/ElianaHarriet/CEIA-lidar-tree-detection.git
cd CEIA-lidar-tree-detection
```

Se usa la URL en HTTPS y no la de SSH: HTTPS no pide claves ni configuración extra, y en una máquina recién formada es lo único que funciona sin pasos previos.

## Correr el setup

```bat
setup.cmd
```

**Ese es el comando principal.** Es idempotente: si algo ya está instalado lo detecta y no lo reinstala, así que se puede correr las veces que haga falta. En la primera corrida hace todo esto:

1. Chequea `git`. Si falta, te deja el link para instalarlo.
2. Instala `uv` (el gestor de librerías de Python) si no está.
3. Instala `micromamba` si no está, y con él crea el entorno `forest` con Python 3.11 y **PDAL** desde conda-forge. PDAL es la librería que procesa las nubes de puntos y en Windows es la parte que más se complica instalar: por eso el setup la baja de conda y no de `pip`.
4. Baja las dependencias del proyecto con `uv`, sin tocar el PDAL de conda.
5. Verifica que `pdal.exe` responde y que `import pdal` funciona.
6. Chequea el vuelo LiDAR y los modelos entrenados, y te dice qué falta.

Al terminar imprime el siguiente paso. Si algo falla, el mensaje dice qué hacer; las causas más comunes están en la [tabla de errores](#errores-frecuentes-en-windows).

## Poner la nube de puntos

El único archivo que no llega con el clon es el vuelo:

| Qué | Cómo se llama | Tamaño |
|---|---|---|
| El vuelo | `IA_LIDAR_Data_001.las` | 4,2 GB (131.301.786 puntos) |
| Dónde va | `forest_lidar_pipeline\data\01_raw\` | — |
| De dónde sale | Lo tiene la institución; hay que pedirlo por el canal que corresponda | — |

```bat
dir forest_lidar_pipeline\data\01_raw\IA_LIDAR_Data_001.las
```

Tiene que aparecer con 4.464.261.021 bytes. **Si no está, la primera etapa falla** con `No input files found in data/01_raw` y no se arregla hasta que el archivo esté en su lugar. El setup ya te avisa si falta.

## Primera corrida

```bat
correr.cmd estado
correr.cmd
```

`correr.cmd estado` es un checklist: entorno, datos, pipeline y salidas, con lo que falta marcado. Si dice que todo está en orden:

```bat
correr.cmd
```

Sin argumentos, `correr.cmd` **aplica los modelos ya entrenados a tu nube de puntos**: recalcula el pipeline desde el vuelo crudo y usa los modelos que vienen en el repositorio, sin re-entrenar nada. Es la corrida que tarda entre 30 y 90 minutos y la que corresponde en el 90 % de los casos.

El script se encarga de preparar el entorno en cada corrida (agrega el `PATH` de PDAL, apunta `uv` al entorno `forest` y le pide que no re-sincronice las librerías), así que no hay que setear variables a mano ni acordarse de nada más.

**Otras variantes:**

| Comando | Qué hace |
|---|---|
| `correr.cmd` | Recalcula el pipeline usando los modelos ya entrenados. La corrida normal. |
| `correr.cmd sin-entrenar` | Igual que el anterior, dicho explícitamente. |
| `correr.cmd completo` | **Entrena todo**: los modelos tabulares se vuelven a ajustar con tus datos. Es la corrida que reproduce los resultados originales del proyecto, y tarda más. |
| `correr.cmd estado` | Checklist de entorno, datos, pipeline y salidas. |
| `correr.cmd verificar` | Compara tus resultados contra los valores de referencia del proyecto. |
| `correr.cmd setup` | Re-sincroniza el entorno. Para correr después de un `git pull`. |
| `correr.cmd dvc <comando>` | Pasa un comando a DVC, por ejemplo `correr.cmd dvc status`. |

## El día a día

Toda sesión nueva arranca igual:

```bat
cd C:\Users\tu_usuario\Documents\CEIA-lidar-tree-detection
correr.cmd estado
```

**Dónde quedan los resultados:** en `forest_lidar_pipeline\data\06_reporting\`. El más consultado es `trees.gpkg`, que se abre en QGIS (ver [entregables](entregables.md)).

**Para verificar que los números coinciden con los del proyecto:**

```bat
correr.cmd verificar
```

Compara la corrida contra `herramientas/referencia_metricas.json` y dice, métrica por métrica, si está dentro de la tolerancia esperada. Sale con código 1 si alguna se desvía, así que también sirve como control automático.

**Si querés empezar de cero**, `make clean` no existe en Windows sin `make`. Lo equivalente es borrar `forest_lidar_pipeline\data\01_raw_tiles`, `data\03_interim`, `data\04_features`, `data\05_models` y `data\06_reporting` y volver a correr `correr.cmd`: el vuelo y las etiquetas de campo no se tocan.

## Errores frecuentes en Windows

| Mensaje | Causa | Acción |
|---|---|---|
| `'pdal' no se reconoce como un comando interno o externo` | La carpeta `Library\bin` del entorno no está en el `PATH` de esa sesión | Usar `correr.cmd`, que la agrega en cada corrida. No correr `uv run` a pelo desde el Símbolo del sistema. |
| `uv` intenta instalar `pdal` y falla, o la corrida se cuelga resincronizando librerías | Falta la variable `UV_NO_SYNC`, así que `uv` re-sincroniza el entorno en cada invocación | Usar `correr.cmd`, que la setea. Nunca `uv run` sin ella. |
| `No input files found in data/01_raw` | Falta el vuelo LiDAR | Pedir `IA_LIDAR_Data_001.las` a la institución y ponerlo en `forest_lidar_pipeline\data\01_raw\`. |
| `MissingDataSource` en `predict_species` | Faltan los modelos entrenados | `git pull`: los artefactos viajan en el repositorio desde el commit `a944fce`. Si el clon es anterior, volvé a clonar. |
| Borraste `data\06_reporting` y ahora git se queja | `make clean` (o un borrado a mano) elimina también archivos que están trackeados | `git checkout -- forest_lidar_pipeline/data/06_reporting` devuelve lo trackeado. |
| `dvc status` dice que decenas de etapas cambiaron | El `dvc.lock` local quedó desincronizado de los datos en disco, típico después de regenerar sin commitear | No es un error: es el lock desincronizado. Con `correr.cmd dvc repro` se re-genera lo que haga falta; con `correr.cmd dvc commit` se actualiza el lock sin regenerar. Los timestamps de los LAZ y GPKGs ya están fijados (`steps/timestamps.py`), así que en la misma máquina no deberían aparecer diferencias de contenido; si quedan, es residuo cosmetico (`training.log`, PNGs re-renderizados con otra versión de matplotlib, bytes distintos entre versiones de PDAL/laszip) — con contenido real idéntico, `dvc commit` es seguro. |
| `CUDA not available` al entrenar PointNet++ | La etapa de PointNet++ necesita GPU y se entrena en el cluster de la universidad | No es un error en local: esa etapa está congelada y sus resultados ya vienen en el repositorio. Dejar `train.gpu_available: false`. |

## Traer actualizaciones

Cuando el repositorio cambia:

```bat
git pull
correr.cmd setup
correr.cmd estado
```

* `git pull` trae el código nuevo, incluidos los modelos entrenados si se actualizaron.
* `correr.cmd setup` re-sincroniza el entorno: solo si cambió `dvc.yaml` o `params.yaml` hace falta re-instalar algo. Si no cambió, responde que todo está al día y no toca nada.
* `correr.cmd estado` confirma que el entorno y los datos quedaron como esperabas.

Si cambió `dvc.lock`, DVC lo avisa: significa que el pipeline avanzó respecto de lo que tenés local. `correr.cmd` lo re-ejecuta solo hasta dejarlo al día.

Para que varias máquinas de tu institución compartan los mismos resultados sin re-generarlos, está el [Camino C del onboarding](onboarding.md#camino-c--compartir-resultados-entre-máquinas) y el remoto DVC propio en [operación](operacion.md).

## Qué sigue en la wiki

| Qué querés saber | Página |
|---|---|
| El flujo completo explicado en siete etapas | [Pipeline en siete etapas](pipeline.md) |
| La instalación paso a paso en macOS o Linux | [Guía rápida](quickstart.md) |
| Qué parámetros se pueden cambiar | [Configuración](config.md) |
| Qué significan los números que publica la guía | [Resultados](resultados.md) |
| Qué archivos abrir en QGIS y con qué programa | [Entregables](entregables.md) |
| El día a día, el cluster de Mendieta y las incidencias | [Operación](operacion.md) |
| Qué significa una palabra técnica | [Glosario](glosario.md) |
| El detalle técnico de cada decisión | [Bitácora](README.md) |
