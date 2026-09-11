# Documentation TODOs - Lista Priorizada

**Fecha:** 2026-06-05  
**Contexto:** Preparación de documentación para escritura de tesis  
**Plan completo:** Ver `2026-06-05-documentation-audit-and-consolidation.md`

---

## 🎯 Objetivos Principales

1. ✅ Consistencia en numeración y estructura (steps/ ↔ data/ ↔ docs/)
2. ✅ Todos los reportes documentados con schemas
3. ✅ Narrativa de desarrollo para tesis (decisiones, alternativas, lecciones)
4. ✅ Fácil navegación desde docs/README.md

---

## 📋 TODOs por Prioridad

### 🔴 CRÍTICO (necesario para comenzar tesis)

#### TODO-1: Tabla de mapeo en docs/README.md
**Tiempo estimado:** 15 min  
**Impacto:** Alto - resuelve confusión de numeración  

**Acción:**
- Agregar tabla explícita: Pipeline Stage → steps/ → data/ → docs/ → DVC stages
- Explicar por qué la numeración es histórica pero funcional
- Enlazar a cada metodología.md correspondiente

**Status actual:** ❌ Not started

---

#### TODO-2: Documentar DTM/DSM (Rasterización)
**Tiempo estimado:** 2 horas  
**Impacto:** Alto - bloque completo sin docs detalladas  

**Opciones:**
- **Opción A:** Usar `docs/05_rasterization/metodología.md` que ya creé (revisar y ajustar)
- **Opción B:** Integrar en `docs/03_preprocessing/metodología.md` existente
- **Opción C:** Crear desde cero con tu estructura preferida

**Contenido necesario:**
- Algoritmos: TIN interpolation (DTM), Max-Z binning (DSM)
- Por qué 2m de resolución
- Schemas de dtm_report.json y dsm_report.json
- Validación de resultados

**Status actual:** ⚠️ Draft creado (necesita revisión)

---

#### TODO-3: Guía de todos los reportes JSON
**Tiempo estimado:** 3 horas  
**Impacto:** Alto - 20 archivos, solo 8 documentados  

**Crear:** `docs/reporting/outputs_reference.md`

**Reportes sin documentar (12 de 20):**
```
⚠️ denoise_report.json
⚠️ tiling_report.json
⚠️ ground_baseline_report.json
⚠️ normalization_report.json
⚠️ dtm_report.json
⚠️ dsm_report.json
⚠️ cleanup_classified_report.json
⚠️ segmentation_watershed_report.json
⚠️ global_ids_report.json
⚠️ (otros según revisión detallada)
```

**Para cada reporte:**
- Propósito y contexto
- JSON schema
- Interpretación de campos
- Ejemplo real del dataset

**Status actual:** ❌ Not started

---

### 🟡 IMPORTANTE (mejora claridad para tesis)

#### TODO-4: Documento de decisiones de diseño
**Tiempo estimado:** 2 horas  
**Impacto:** Medio-Alto - contexto crítico para memoria  

**Crear:** `docs/00_contexto/design_decisions.md`

**Decisiones a documentar:**
- Stack técnico: ¿Por qué DVC + uv? (vs Poetry, vs Conda)
- ¿Por qué VWF pixel-level + Watershed? (vs LMF tile-mean)
- ¿Por qué 0.5m CHM? (vs 0.25m o 1m)
- ¿Por qué 2m DTM/DSM? (vs 1m o 5m)
- ¿Por qué GeoPackage? (vs Shapefile)
- ¿Por qué procesamiento por tile? (vs monolítico)
- ¿Por qué TIN para DTM? (vs IDW)
- ¿Por qué Max-Z para DSM? (vs Mean-Z)

**Status actual:** ❌ Not started

---

#### TODO-5: Expandir metodologías con secciones faltantes
**Tiempo estimado:** 3 horas (30 min por doc)  
**Impacto:** Medio - enriquece narrativa  

**Archivos a actualizar:**
- `docs/01_ingestion/metodología.md`
- `docs/02_classification/metodología.md`
- `docs/03_preprocessing/metodología.md`
- `docs/04_segmentation/metodología.md`
- `docs/06_site_summary/site_summary.md`

**Agregar secciones:**
- **Alternativas consideradas:** Qué otras opciones evaluaste
- **Lecciones aprendidas:** Qué cambiarías si empezaras de nuevo
- **Validación:** Cómo verificas que funciona correctamente
- **Trade-offs:** Qué sacrificaste (velocidad vs precisión, etc.)

**Status actual:** ⚠️ Parcial (algunos docs tienen esto, otros no)

---

#### TODO-6: Timeline de desarrollo
**Tiempo estimado:** 1.5 horas  
**Impacto:** Medio - contexto temporal para tesis  

**Crear:** `docs/00_contexto/development_timeline.md`

**Contenido:**
- Sprint 1-6: Qué se logró en cada sprint
- Refactors mayores (ej: LMF → VWF+Watershed)
- Bloqueadores y soluciones
- Evolución de métricas (F1: 0.48 → 0.82)
- Hitos clave (primer pipeline end-to-end, validación contra Copa.shp, etc.)

**Fuente:** Git log e informes de avance

**Status actual:** ❌ Not started

---

### 🟢 DESEABLE (pulido final)

#### TODO-7: Actualizar estado en docs/README.md
**Tiempo estimado:** 30 min  
**Impacto:** Bajo - cosmético pero profesional  

**Cambios:**
- Marcar `05_rasterization` como ✅ Completo (cuando esté listo)
- Marcar `06_site_summary` como ✅ Completo (ya está)
- Actualizar descripción de cada bloque
- Agregar enlaces a reportes

**Status actual:** ⚠️ Parcial (algunos desactualizados)

---

#### TODO-8: Índice de figuras
**Tiempo estimado:** 1 hora  
**Impacto:** Bajo - útil pero no bloqueante  

**Crear:** `docs/informes/figures_index.md`

**Contenido:**
- Catálogo de todas las figuras generadas
- Ubicación de cada figura
- Script que la generó
- Cuándo usarla en la tesis

**Status actual:** ❌ Not started

---

#### TODO-9: Estructura de tesis scaffold
**Tiempo estimado:** 1 hora  
**Impacto:** Bajo - planificación adelantada  

**Crear:** `docs/informes/thesis_structure.md`

**Contenido:**
- Outline de capítulos
- Mapeo: capítulo → docs existentes
- Qué falta escribir (vs. qué ya está en docs/)

**Status actual:** ❌ Not started

---

#### TODO-10: Cross-referencias entre docs
**Tiempo estimado:** 1 hora  
**Impacto:** Bajo - mejor navegación  

**Acción:**
- Agregar links entre metodologías relacionadas
- Ej: segmentation → rasterization (usa CHM del DSM)
- Ej: site_summary → segmentation (usa trees.gpkg)

**Status actual:** ⚠️ Algunos links existen, muchos faltan

---

## 📊 Resumen de Esfuerzo

| Prioridad | TODOs | Tiempo Total | Impacto |
|-----------|-------|--------------|---------|
| 🔴 CRÍTICO | 3 | ~5.5 horas | Alto |
| 🟡 IMPORTANTE | 3 | ~6.5 horas | Medio-Alto |
| 🟢 DESEABLE | 4 | ~3.5 horas | Bajo-Medio |
| **TOTAL** | **10** | **~15.5 horas** | - |

---

## 🚀 Propuesta de Orden de Ejecución

### Sesión 1: Arreglos Estructurales (1-2 horas)
1. **TODO-1:** Tabla de mapeo en docs/README.md (15 min)
2. **TODO-2:** Revisar/ajustar docs de rasterización (30-60 min)
3. **TODO-7:** Actualizar estado en docs/README.md (30 min)

**Resultado:** Estructura clara, navegación funcional

---

### Sesión 2: Documentar Reportes (3-4 horas)
4. **TODO-3:** Guía completa de reportes JSON (3 horas)

**Resultado:** Todos los outputs explicados con schemas

---

### Sesión 3: Narrativa de Diseño (3-4 horas)
5. **TODO-4:** Decisiones de diseño (2 horas)
6. **TODO-6:** Timeline de desarrollo (1.5 horas)

**Resultado:** Contexto para escribir la memoria

---

### Sesión 4: Enriquecimiento (3-4 horas)
7. **TODO-5:** Expandir metodologías con secciones faltantes (3 horas)

**Resultado:** Docs más completas y reflexivas

---

### Sesión 5: Pulido Final (Opcional, 2-3 horas)
8. **TODO-8:** Índice de figuras (1 hora)
9. **TODO-9:** Estructura de tesis (1 hora)
10. **TODO-10:** Cross-referencias (1 hora)

**Resultado:** Documentación pulida y profesional

---

## 🎯 Milestone: "Thesis-Ready Documentation"

**Criterios de éxito:**

✅ Cualquiera puede navegar desde `docs/README.md` y encontrar:
  - Explicación de cada bloque del pipeline
  - Schema de cada reporte generado
  - Razón de cada decisión técnica importante

✅ La memoria se puede empezar a escribir usando:
  - Metodologías como base técnica
  - Design decisions como justificación
  - Timeline como narrativa de progreso

✅ No hay:
  - Broken links entre documentos
  - Reportes sin explicar
  - Decisiones sin documentar

---

## 💭 Decisiones Pendientes

Antes de comenzar, necesito tu input en:

### Decisión 1: ¿Qué hacer con docs/05_rasterization/?

**Opciones:**
- **A:** Usar el que creé, pero revisarlo juntos y ajustar
- **B:** Crear uno más corto/enfocado
- **C:** Integrar en docs/03_preprocessing/ en lugar de archivo separado

**Mi recomendación:** Opción A (ya tengo el contenido, solo ajustamos)

---

### Decisión 2: ¿Orden de ejecución?

**Opciones:**
- **A:** Seguir el orden propuesto (Sesión 1 → 5)
- **B:** Priorizar TODO-3 primero (reportes) porque es lo más urgente
- **C:** Priorizar TODO-4 + TODO-6 primero (narrativa de diseño)

**Mi recomendación:** Opción A (fixes estructurales primero)

---

### Decisión 3: ¿Nivel de detalle?

**Para cada TODO, ¿prefieres?**
- **Nivel 1:** Ejecutivo (solo lo esencial, ~30% del tiempo estimado)
- **Nivel 2:** Completo (lo propuesto arriba, 100% del tiempo)
- **Nivel 3:** Exhaustivo (todo + ejemplos + diagramas, ~150% del tiempo)

**Mi recomendación:** Nivel 2 para CRÍTICOS, Nivel 1 para DESEABLES

---

## 📝 Próximos Pasos

**Ahora tú decides:**

1. ¿Con qué TODO empezamos?
2. ¿Qué nivel de detalle querés?
3. ¿Hay algo en el análisis que falta o está mal?

**Formato de respuesta sugerido:**
```
Empezar con: TODO-X
Nivel de detalle: N
Comentarios adicionales: ...
```

---

**Estado de este plan:** ✅ Análisis completo, esperando decisión de implementación
