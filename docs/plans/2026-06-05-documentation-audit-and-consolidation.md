# Documentation Audit and Consolidation Plan

> **Documento archivado - plan de trabajo de junio de 2026. Conservado por historial.**
>
> Plan histórico de auditoría y consolidación de documentación. No forma parte de la entrega; se conserva por trazabilidad.

**Fecha:** 5 de junio de 2026  
**Objetivo:** Consolidar la documentación del proyecto para la preparación de tesis

---

## 🔍 Current State Analysis

### Inconsistencies Identified

#### 1. **Numbering Mismatch Between steps/, data/, and docs/**

**Problem:** The numbering is inconsistent across the three main directories:

| steps/          | data/           | docs/            | Issue |
|-----------------|-----------------|------------------|-------|
| 01_ingestion    | 01_raw          | 01_ingestion     | ✅ OK |
| 02_classification | ❌ N/A       | 02_classification | data missing |
| 03_normalization | 03_interim     | 03_preprocessing | ⚠️ naming mismatch |
| 04_rasterization | 04_features    | ❌ missing       | docs missing |
| 05_segmentation | 04_features     | 04_segmentation  | ⚠️ number mismatch |
| 06_site_summary | 06_reporting    | 06_site_summary  | ⚠️ number skip (05 missing) |

**Root cause:** 
- `data/` uses functional naming (raw, interim, features, reporting)
- `steps/` and `docs/` use sequential numbering but diverged over time
- Missing docs for rasterization (04)
- Missing "05" folder in docs (jumps from 04_segmentation to 06_site_summary)

#### 2. **Missing Documentation**

**Gaps identified:**
- ❌ No `docs/04_rasterization/` folder (DTM/DSM generation)
- ❌ No `docs/05_*/` folder (numbering gap)
- ⚠️ `docs/06_site_summary/site_summary.md` exists but `docs/README.md` lists it as incomplete
- ❌ No comprehensive explanation of ALL reporting outputs (19 files in data/06_reporting/)
- ❌ No design decisions document explaining WHY choices were made
- ❌ No development narrative for thesis context

#### 3. **Reporting Outputs Documentation Gap**

**Current reporting files (20 total):**
```
classification_report.json           ✅ Documented in 02_classification
cleanup_classified_report.json       ⚠️ Mentioned in README, no deep docs
consistency_report.json              ✅ Documented in 01_ingestion
denoise_report.json                  ⚠️ Mentioned in README, no deep docs
dsm_report.json                      ⚠️ Mentioned in README, no deep docs
dtm_report.json                      ⚠️ Mentioned in README, no deep docs
eda_report.json                      ✅ Documented in 01_ingestion
global_ids_report.json               ⚠️ Mentioned in README, no deep docs
ground_baseline_report.json          ⚠️ Mentioned in README, no deep docs
label_ingestion_report.json          ✅ Documented in 01_ingestion
normalization_report.json            ⚠️ Mentioned in README, no deep docs
segmentation_report.json             ✅ Documented in 04_segmentation
segmentation_validation_report.json  ✅ Documented in 04_segmentation
segmentation_watershed_report.json   ⚠️ Mentioned in README, no deep docs
site_summary_report.json             ✅ Documented in 06_site_summary
site_summary_table.csv               ✅ Documented in 06_site_summary
site_summary_tiles.geojson           ✅ Documented in 06_site_summary
tiling_report.json                   ⚠️ Mentioned in README, no deep docs
tree_outputs_report.json             ✅ Documented in 04_segmentation
trees.gpkg                           ✅ Documented in 04_segmentation
```

**Legend:**
- ✅ = Full documentation with schema and interpretation
- ⚠️ = Mentioned but no detailed schema/interpretation
- ❌ = Not documented

---

## 🎯 Goals for Thesis-Ready Documentation

### 1. **Consistency**
- Align numbering across steps/, data/, and docs/
- Clear mapping between pipeline stages and documentation

### 2. **Completeness**
- Document ALL reporting outputs with:
  - Purpose and context
  - JSON schema / CSV structure
  - Interpretation guide
  - Example values
  
### 3. **Narrative for Thesis**
- Development timeline and decisions
- Technical challenges and solutions
- Why certain algorithms were chosen
- Trade-offs and alternatives considered

### 4. **Accessibility**
- Easy navigation from docs/README.md
- Cross-references between related docs
- Clear separation: technical docs vs. thesis narrative

---

## 📋 Action Items

### Phase 1: Fix Structural Issues (Priority: HIGH)

#### Task 1.1: Resolve docs/ numbering inconsistency
- [ ] Decision: Keep current numbering or renumber?
  - Option A: Keep as-is, add explicit mapping table in docs/README.md
  - Option B: Renumber docs to match pipeline flow exactly
  - **Recommendation: Option A** (less disruptive, clear mapping)

#### Task 1.2: Create missing documentation folders
- [ ] Create `docs/05_rasterization/` with metodología.md
  - DTM generation (TIN interpolation)
  - DSM generation (max-Z binning + gap-fill)
  - Report schemas

#### Task 1.3: Update docs/README.md
- [ ] Add explicit mapping table: steps/ ↔ data/ ↔ docs/
- [ ] Update status: mark 06_site_summary as ✅ Complete
- [ ] Add links to all metodología.md files

### Phase 2: Document All Reporting Outputs (Priority: HIGH)

#### Task 2.1: Create comprehensive reporting guide
- [ ] New file: `docs/reporting/outputs_reference.md`
- [ ] Document each of the 20 reporting files:
  - JSON structure
  - Field meanings
  - How to interpret values
  - When it's generated
  - Dependencies

#### Task 2.2: Add report schemas to relevant docs
- [ ] `docs/03_preprocessing/`: ground_baseline_report, normalization_report
- [ ] `docs/05_rasterization/`: dtm_report, dsm_report, cleanup_classified_report
- [ ] `docs/04_segmentation/`: update with watershed_report details

### Phase 3: Development Narrative (Priority: MEDIUM)

#### Task 3.1: Create design decisions document
- [ ] New file: `docs/00_contexto/design_decisions.md`
- [ ] Content:
  - Why DVC + uv (not poetry, not conda)
  - Why this classification scheme (class 0/2/7)
  - Why VWF pixel-level + Watershed (not LMF tile-mean)
  - Why 0.5m CHM resolution
  - Why 2m DTM/DSM resolution
  - Why GeoPackage for trees (not Shapefile)
  - Why per-tile processing (not monolithic)

#### Task 3.2: Create development timeline document
- [ ] New file: `docs/00_contexto/development_timeline.md`
- [ ] Content:
  - Sprint structure and deliverables
  - Major refactors and why
  - Validation strategy evolution
  - Performance optimizations made

#### Task 3.3: Expand methodology narratives
- [ ] Each metodología.md should have:
  - **Context:** Why this step is needed
  - **Alternatives considered:** What else was evaluated
  - **Implementation:** Technical details (already present)
  - **Validation:** How we verify correctness
  - **Results:** Quantitative outcomes
  - **Lessons learned:** What would we do differently

### Phase 4: Thesis-Specific Documents (Priority: LOW)

#### Task 4.1: Create thesis structure scaffold
- [ ] New file: `docs/informes/thesis_structure.md`
- [ ] Outline chapters and map to existing docs

#### Task 4.2: Create figures and visualizations index
- [ ] New file: `docs/informes/figures_index.md`
- [ ] Catalog all generated figures
- [ ] Link to source data and generation scripts

---

## 🗺️ Proposed Documentation Structure (Final)

```
docs/
├── README.md                          # Updated with mapping table
├── 00_contexto/
│   ├── metodología.md                 # ✅ Existing - Project origin
│   ├── design_decisions.md            # 🆕 NEW - Why choices were made
│   └── development_timeline.md        # 🆕 NEW - Sprint-by-sprint progress
├── 01_ingestion/
│   └── metodología.md                 # ✅ Existing - Complete
├── 02_classification/
│   ├── metodología.md                 # ✅ Existing - Complete
│   └── README.md                      # ✅ Existing - Operational guide
├── 03_preprocessing/
│   └── metodología.md                 # ✅ Existing - HAG normalization
├── 04_segmentation/
│   └── metodología.md                 # ✅ Existing - Complete
├── 05_rasterization/
│   └── metodología.md                 # 🆕 NEW - DTM/DSM generation
├── 06_site_summary/
│   └── site_summary.md                # ✅ Existing - Complete
├── reporting/
│   └── outputs_reference.md           # 🆕 NEW - All 20 reports documented
├── informes/
│   ├── 2026-05-22-informe-avance-01.md  # ✅ Existing
│   ├── thesis_structure.md            # 🆕 NEW - Thesis outline
│   └── figures_index.md               # 🆕 NEW - Visual assets catalog
└── plans/
    ├── 2026-06-04-geojson-tile-metrics-export.md  # ✅ Existing
    └── 2026-06-05-documentation-audit-and-consolidation.md  # 🆕 THIS FILE
```

---

## 📊 Mapping Table: Pipeline Stages ↔ Directories

| Stage | steps/              | data/           | docs/             | DVC Stage Name(s) |
|-------|---------------------|-----------------|-------------------|-------------------|
| 1     | 01_ingestion        | 01_raw, 01_raw_tiles | 01_ingestion | tiling, eda, denoise, ingest_labels, consistency_check |
| 2     | 02_classification   | 03_interim      | 02_classification | classify_ground_veg |
| 3     | 03_normalization    | 04_features     | 03_preprocessing  | check_ground_baseline, normalize_heights |
| 4     | 04_rasterization    | 04_features     | 05_rasterization  | generate_dtm, generate_dsm, cleanup_classified |
| 5     | 05_segmentation     | 04_features, 06_reporting | 04_segmentation | param_sweep, segment_trees, validate_segmentation, consolidate_global_ids, generate_tree_outputs, clean_border_tiles |
| 6     | 06_site_summary     | 06_reporting    | 06_site_summary   | generate_site_summary |

**Note:** The numbering mismatch is historical. We maintain it for stability but provide this table for navigation.

---

## 🚀 Implementation Order

1. **Immediate (Today):**
   - Create docs/05_rasterization/metodología.md
   - Create docs/reporting/outputs_reference.md
   - Update docs/README.md with mapping table

2. **Short-term (This week):**
   - Create design_decisions.md
   - Expand all metodología.md with "Alternatives" and "Lessons" sections
   - Document all 20 reporting outputs

3. **Medium-term (Next week):**
   - Create development_timeline.md
   - Create thesis_structure.md
   - Create figures_index.md

---

## ✅ Success Criteria

Documentation is "thesis-ready" when:

1. ✅ Anyone can navigate from docs/README.md to find any pipeline component
2. ✅ Every reporting output has a schema and interpretation guide
3. ✅ Every major technical decision has documented rationale
4. ✅ Development timeline shows progression from MVP to final state
5. ✅ Thesis structure maps cleanly to existing documentation
6. ✅ No broken cross-references
7. ✅ All "🔜 Pendiente" markers in docs/README.md are resolved or have ETAs

---

## 📝 Notes

- This plan preserves existing documentation (don't break what works)
- Focuses on ADDING context, not rewriting existing technical docs
- Designed to support thesis writing without becoming the thesis itself
- Maintains separation between operational docs (steps/README.md) and conceptual docs (docs/metodología.md)
