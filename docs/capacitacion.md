---
orphan: true
---

# Capacitación: cómo dar la sesión de inducción

> Esta página es para quien **dicta** la sesión de inducción al equipo de INTA. No es la guía de uso: esa es el [onboarding](onboarding.md), que es lo que se lleva el participante. Esta página dice qué hacer, en qué orden y cómo saber si la sesión sirvió.

**Duración estimada:** 75 minutos.
**Audiencia:** técnicos de campo y de laboratorio, sin formación en programación.
**Material mínimo:** una pantalla, QGIS instalado y el zip de entregables descargado.

## Antes de la sesión

| # | Tarea | Por qué |
|---|---|---|
| 1 | Instalá QGIS 3.44 o superior en la máquina de la sala | Es la mitad de la sesión. Si se instala en vivo, se pierden 20 minutos |
| 2 | Descargá el `entregables_INTA_Yuto.zip` y descomprimilo | Por si la sala no tiene internet |
| 3 | Tené abierto el [onboarding](onboarding.md) en el navegador | Es el documento que va a quedar como material de consulta |
| 4 | Decidí si vas a compartir pantalla o a proyectar | Si compartís pantalla, probá el zoom y el scroll antes |

Si la sala no tiene internet, la sesión se puede dar **completa** con el zip: el mapa, la ficha de un árbol, los filtros de QGIS y la lectura de los números no necesitan nada del proyecto.

## La agenda, minuto a minuto

| Minutos | Bloque | Qué hacés | Qué tiene que salir |
|---|---|---|---|
| 0–10 | **Qué hace la herramienta** | Recorrés la tabla de la [Etapa 1](onboarding.md#etapa-1--saber-qué-hace-la-herramienta-10-min) con las siete ideas: LiDAR, nube de puntos, teselas, segmentación, modelo, predicción. Sin comandos. | Que todos usen un vocabulario común |
| 10–25 | **El mapa** | Abrís el proyecto QGIS desde el zip. Zoom to Layer. Mostrás las 5 capas y las dos capturas de la guía. | Que ven el predio y saben qué capa es cuál |
| 25–40 | **Un árbol de punta a punta** | Hacés clic en un punto, mostrás la ficha, leés la confianza en voz alta. Decidí un árbol con confianza media (0,50 / 0,50) y usalo para mostrar qué hacer con las dudas. | Que saben qué mirar en un árbol y qué hacer cuando el modelo duda |
| 40–55 | **Material para campo** | Armás un filtro en QGIS en vivo: codominantes con confianza alta y más de 15 m. Guardás el resultado. | Que pueden sacar su propia lista de árboles |
| 55–65 | **Qué significan los números** | La tabla de la [Etapa 6](onboarding.md#etapa-6--leer-los-números-sin-engañarte-15-min). Insistí en la diferencia entre 0,705, 0,580 y 0,972. | Que salen de la sala sabiendo cuál es el número de referencia |
| 65–75 | **Cierre** | Qué NO hace la herramienta y, sobre todo, el plan de muestreo: los 20 árboles que faltan. Terminá con a quién le escriben. | Que salgan con una idea de para qué sirve su trabajo |

**Lo que NO va a la sesión:** correr `dvc repro`. Tarda entre 30 y 90 minutos y no se puede sostener en una sesión de 75'. Se explica en la [Etapa 7](onboarding.md#etapa-7--correr-el-pipeline-en-tu-máquina) y se deja como material de seguimiento para quien lo necesite.

## Las tres preguntas que siempre aparecen

Prepará estas tres respuestas. Salen en casi todas las sesiones.

**"¿Esto sirve para un inventario oficial?"**

Todavía no, y es importante decirlo. El modelo clasifica en **grupo ecológico** (dominante o codominante), no en familia botánica, que era lo que pedía el encargo original. Antes de usarlo en inventarios hay que validar con INTA que el grupo sirve para las decisiones que se toman. Es un paso pendiente, no un defecto.

**"¿Los 2.442 árboles son los que hay en el predio?"**

No, son tres números distintos y conviene no mezclarlos:

| Número | Qué es |
|---|---|
| 2.442 | Los árboles que **detectó el láser**, sin verificar uno por uno |
| 48 | Los árboles del **inventario de campo** |
| 38 | Los que se **pudieron vincular** entre el campo y el láser, y son los que se usaron para evaluar el modelo |

**"¿El 97 % de aciertos no es buenísimo?"**

No. Es el modelo aplicado a los mismos 38 árboles con los que se entrenó: mide memoria, no desempeño. El número de referencia para tomar decisiones es **0,580**, y el [error más común es reportar el 0,972 como si fuera el desempeño real](onboarding.md#etapa-6--leer-los-números-sin-engañarte-15-min).

## Los errores típicos del participante nuevo

Ninguno es culpa de quien aprende: son las trampas de la herramienta. Anticipalos en la sesión.

| Lo que pasa | Por qué | Qué hacer en el momento |
|---|---|---|
| Abre el `.qgz` en vez del `.qgs` | Los dos se ven igual en el explorador de archivos | Decir "el `.qgs`", y no `.qgz`. El `.qgz` guarda rutas y se rompe si se mueve la carpeta |
| El mapa abre blanco | QGIS no aplicó el encuadre | Clic derecho en `species_predictions` → **Zoom to Layer** |
| "Invalid Data Source" en 3 capas | En un clon nuevo falta correr el pipeline | Con el zip descomprimido no pasa: las cinco capas están |
| Clica y no le sale nada | Clickeó el fondo, no el punto | Los árboles son los puntitos de color. El fondo es la imagen |
| Cree que el 0,972 es el desempeño | Está en el reporte consolidado, al lado de los otros | Volver a la [Etapa 6](onboarding.md#etapa-6--leer-los-números-sin-engañarte-15-min). Volver atrás no es un fracaso |
| Corre `dvc repro` y falla con `No input files found` | El vuelo crudo no viene con el proyecto | No es un error de él. El archivo va en `data/01_raw/` y lo tiene la institución |
| Confunde "48 árboles" con "2.442" | Son cosas distintas | Volver a la pregunta frecuente de arriba |

## Cómo saber si la sesión sirvió

Una prueba corta, de 20 minutos, con **una persona que no estuvo en la sesión**. Se hace sin ayuda: le pedís las cuatro tareas y anotá si las puede hacer sola.

| # | Tarea | Cómo se evalúa |
|---|---|---|
| 1 | Abrir el mapa y decir qué son las 5 capas | Conoce el mapa |
| 2 | Encontrar un árbol dominante con confianza alta y dar su `treeID` y su altura | Lee un árbol |
| 3 | Armar una lista de 10 árboles codominantes de más de 15 m, apta para campo | Produce material de trabajo |
| 4 | Decir qué número usar para tomar decisiones y por qué no el otro | Entiende los límites |

**Regla de aprobación:**

- **4 de 4 sin ayuda**: la sesión sirvió.
- **3 de 4**: sirvió, con un tema para reforzar. Si falló la 4, repetí el bloque de los números.
- **2 o menos**: el problema no es la persona, es la sesión. Repasá qué hay que explicar mejor: el bloque de las 5 capas es el que más se olvida, y el de los números el que más cuesta.

Si la prueba falla, lo más útil es **anotar en qué tarea se trabó**: esa tarea es la que hay que reforzar en la próxima sesión, y probablemente también en la guía.

## Si querés seguir después

| Quién quiere seguir | Por dónde |
|---|---|
| Va a filtrar y sacar material de campo | La [Etapa 5](onboarding.md#etapa-5--sacar-material-para-campo-20-min) y la página de [Herramientas](herramientas) |
| Va a correr el pipeline en su máquina | La [Etapa 7](onboarding.md#etapa-7--correr-el-pipeline-en-tu-máquina), los tres caminos |
| Va a auditar un árbol concreto | `inspect_tree.py --tree-id 3` |
| Va a buscar dónde falló el modelo | `field_disagreements.py --level grupo` |
| Va a etiquetar más árboles | El [informe de factibilidad](08_model/HU8_factibilidad.md) con el plan de muestreo |

## Materiales de la sesión

| Material | Dónde |
|---|---|
| La guía que se lleva el participante | [onboarding](onboarding.md) |
| El mapa y los entregables | `entregables_INTA_Yuto.zip` (se arma con `uv run python herramientas/scripts/empaquetar_entregables.py`) |
| La wiki completa | <https://elianaharriet.github.io/CEIA-lidar-tree-detection/> |
| El detalle técnico, para quien pregunta en profundidad | [Operación](operacion.md), [Resultados](resultados.md) y el [glosario](glosario.md) |
