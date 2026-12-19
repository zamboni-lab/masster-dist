# MASSter Agent Guide

Use this guide when inspecting, analysing, or automating a MASSter workflow for
LC-MS(/MS) data. Treat the public package namespace as the stable interface:

```python
import masster

sample = masster.Sample("run.sample5")
study = masster.Study("study-folder")
wizard = masster.Wizard(source="raw-folder", folder="study-folder")
```

Do not rely on private modules (names starting with `_`) or mutate dataframe
internals unless the user explicitly asks for a low-level repair.

The user manual is the wiki: <https://github.com/zamboni-lab/masster-dist/wiki>.
Page names are cited below as *Wiki: Page-Name*
(`https://github.com/zamboni-lab/masster-dist/wiki/Page-Name`). The wiki is
partly AI-drafted and contains errors; where it disagrees with this guide or
with `help(...)` on the installed version, trust this guide and `help(...)`.

## Start with inspection

Before choosing an operation, inspect state and check its prerequisites. These
helpers are read-only and JSON-serializable; they neither load data nor run
processing.

```python
state = masster.describe_state(sample_or_study)
workflow = masster.describe_workflow(sample_or_study)
report = masster.validate_state(sample_or_study)
ready = masster.validate_workflow(sample_or_study, "find_ms2")
```

Only call an operation after its workflow report is valid. If it is invalid,
use the returned error messages to identify the missing prerequisite. Do not
invent missing data or mark workflow stages complete manually.

For a quick human-readable overview use `obj.info()`; `obj.history` (a dict,
not a method) records every processing step with its parameters.

## Installation and input files

- Python `>=3.12`. Install from the public index:
  `uv add --index https://zamboni-lab.github.io/masster-dist/simple masster`
  (*Wiki: Installation*). Check `masster.__version__`.
- Readable inputs in the public distribution:
  - SCIEX `.wiff` and Thermo `.raw`: **Windows only** (vendor .NET readers).
    Multi-sample `.wiff` files take `sample_idx=`.
  - `.mzML` and `.mz5` on any OS (`.mz5` is preferred for large files).
  - `.sample5` (processed `Sample`) and `.study5` (processed `Study`).
- **Not supported** in the public version: Bruker / Agilent `.d` and SCIEX
  `.wiff2`. Convert them to mzML/mz5 (profile mode) with ProteoWizard.
- Prefer vendor raw files or **profile** mzML/mz5: MASSter centroids itself.
- `Sample(filename, type="ztscan")` marks SCIEX ZTScan DIA data (valid `type`
  values: `"dda"`, `"ztscan"`, or `None` for auto-detect).

## Core object model

`Sample` represents one acquisition. Its principal tables and attributes are:

- `scans_df` and `ms1_df`: scan metadata and MS1 peaks (when loaded).
- `features_df`: detected chromatographic features.
- `id_df`: library matches for features.
- `lib_df` and `lib_ms2`: currently loaded identification library and MS2 fragments.
- `polarity`, `timestamp` (ISO-8601 acquisition time), `parameters`, and `history`.

Call `sample.close()` when finished with a raw/open acquisition to release open
file handles.

`Study` combines multiple samples. Its principal tables are:

- `samples_df`: sample metadata (`sample_type` in `"sample"`, `"qc"`, `"blank"`,
  `"ms2"`; `sample_group`; `sample_batch`; `sample_sequence`; `sample_timestamp`;
  `sample_color`) and per-sample counts (`num_features`, `num_ms1`, `num_ms2`).
- `features_df`: combined sample-level features.
- `consensus_df`: aligned and merged consensus features (the main result table).
- `consensus_mapping_df` and `consensus_ms2`: feature-to-consensus links and
  consensus-associated MS2 spectra.
- `id_df`, `lib_df`, and `lib_ms2`: study-level identification results and library.
- `diff_df`: differential comparison definitions.

Identifiers: `*_uid` (`feature_uid`, `sample_uid`, `consensus_uid`) are stable
UUID strings; use them for exports and cross-referencing. `*_id`
(`feature_id`, `sample_id`, `consensus_id`, `lib_id`) are fast integer indices
that can change after filtering or reprocessing. Obtain the semantic table
contract instead of guessing column names:

```python
masster.schema_names()
masster.describe_schema("features")
masster.validate_schema("consensus", study.consensus_df)
```

Other public classes: `Spectrum` (one spectrum; `.plot()`, `.to_dict()`,
centroiding/cleaning helpers), `Chromatogram` (one trace; `.plot()`,
`.integrate()`), `Lib` (identification library). `sample.get_ms2(feature_id)`
returns `Spectrum` objects; `sample.get_eic(mz, mz_tol=...)` returns
a `Chromatogram`.

### Units

- `mz` in `features_df`, `consensus_df`, and `lib_df` is in **Da**.
- `rt`, `rt_start`, `rt_end`, `chrom_start`, and `chrom_end` in `features_df`
  and `consensus_df` are in **minutes**.
- Library `rt` (in `.csv`/`.json`/`lib_df`), `rt_delta` in `id_df`, `chrom_fwhm`
  in `find_features()`, and `rt_tol` parameters in `align()`, `merge()`,
  `fill()`, and `identify()` are in **seconds**.

## Storage formats

- **`.sample5` and `.study5` (format v4.0, SQLite)**: `sample.save()` and
  `study.save()` write SQLite v4.0 by default: compressed, atomic writes,
  partial loading. Legacy HDF5 files (`sample5` v1/v2, `study5` v1-v3) are
  detected and loaded transparently, and can still be written with
  `sample.save(version="v2")` / `study.save(version="v3")`. The read-only
  `masster-light` package also loads both.
- `sample.save()` writes next to the input file unless `filename=` is given.
  `study.save()` appends a `_YYYYMMDD-HHMMSS` timestamp to the filename by
  default; pass `add_timestamp=False` to write an exact name. It returns the path.
- **Libraries**: `lib_load()` accepts built-in metabolic models
  (`"hsapiens"`/`"human"`, `"scerevisiae"`/`"yeast"`, `"ecoli"`, `"core"`,
  `"aa"`, `"chebi"`), `.csv`, `.json`, `.msp`/`.msp.zip`, `.mgf`/`.mgf.zip`,
  `.lib5` (HDF5), and `.lib3` (compact SQLite). Save a loaded library with
  `lib_save("lib.lib3")`. `lib_load(..., polarity=, adducts=, iso=)` controls
  the generated adducts and isotopologues.

## Workflow order

### Automated `Wizard` (recommended entry point)

For end-to-end batch processing from raw files to a finished study
(*Wiki: Tutorial-Wizard*):

1. `wiz = masster.Wizard(source=..., folder=..., polarity=None, num_cores=6, peak_detection="mzforge")`.
   `source` is searched recursively only if `search_subfolders=True`; polarity is
   detected when omitted. `peak_detection` accepts `"mzforge"` (default; runs
   single-pass native Rust `mzforge.export_features_sample5` — feature detection,
   `z <= 2` isotopes, `z <= 2` adducts, HRMS-prioritized MS2 linking/scoring,
   `.sample5` + `.mgf` export — with `plot_samples=False` by default, falling
   back to `Sample.find_features(engine="mzforge")` or OpenMS `"legacy"` if
   unavailable) or `"legacy"` (OpenMS, `plot_samples=True` by default). Both
   engines default to scan-local `snr=2.0` (`noise=None`).
2. `wiz.create_scripts()` writes `1_processing.py`, `2_annotation.py` (marimo
   notebook for loading and annotation), `3_analysis.py` (marimo notebook for
   differential analysis and plots), and `pyproject.toml` into `folder`.
   Existing scripts are kept individually so user edits survive re-runs
   (`overwrite=True` replaces them). `chrom_fwhm` (and `noise` only when `snr=None`)
   is estimated from one data file when `1_processing.py` is written.
3. `wiz.test_only()` processes one file; `wiz.test_and_run()` tests then runs
   the full batch; `wiz.run(skip_study=False)` runs directly. The scripts can
   also be run as `uv run python 1_processing.py`. Processing resumes: files
   that already have a `.sample5` are skipped (delete them, or set
   `"resume_enabled": False` in the script, to restart). Worker pools retry unfinished
   files with fewer workers if a worker dies.
4. Tune by editing `1_processing.py`, then re-test. Common fixes: no or too few
   peaks -> lower `noise` or `chrom_peak_snr`; too many noisy peaks -> raise
   them; wrong peak shapes -> set `chrom_fwhm` to the chromatography; poor
   alignment -> increase `rt_tol`; features seen in too few samples -> raise
   the minimum samples per feature.

### Single `Sample`

(*Wiki: Tutorial-Sample-Analysis*)

1. `sample = masster.Sample("run.raw")` (or `.wiff`, `.mzML`, `.mz5`,
   `.sample5`; `sample_idx=` for multi-sample `.wiff`; `type="ztscan"` for
   ZTScan).
2. `find_features(chrom_fwhm=None, noise=None, snr=2.0, chrom_peak_snr=5.0, tol_ppm=None, *, engine="auto")`.
   By default (`engine="auto"`), `mzforge` is used when installed (reading the
   raw/mzML file on disk directly, or falling back automatically to `ms1_df`
   when no source file is accessible), with automatic fallback to OpenMS
   (`engine="legacy"`). Leave `chrom_fwhm`, `noise`, and `tol_ppm` unset (`None`)
   for automatic per-file estimation in `mzforge`, or pin `chrom_fwhm` (seconds,
   e.g. `0.5` for short gradients, `2.0` for ~15 min gradients) across a study;
   `chrom_peak_snr` `5.0` (permissive) to `10.0` (strict). For fast MS1-free
   loading with `mzforge`, use `sample.load_noms1("run.wiff2")` (or
   `Sample("run.wiff2", cachelevel=[2])`) before `sample.find_features()`.
   Deisotoping is built in.
3. Optionally filter: `features_filter(coherence=0.4, prominence_scaled=2.0)`
   (keeps matching features) or `features_filter(features_select(...))`;
   `features_delete(features_select(...))` removes them. Use the canonical
   short names (`coherence`, `sanity`, `gaussianity`, `prominence_scaled`,
   `mz=[lo, hi]`, `rt=[lo, hi]`, `inty`, `iso`); `Sample.features_select` does
   **not** accept legacy `chrom_*` keyword names. A scalar means minimum, a
   two-element list means a range.
4. `find_adducts()` (polarity guessed from scans; or `adducts="pos"`/`"neg"`
   or a list in OpenMS syntax `"formula:charge:probability"`, e.g.
   `["+H:1:0.65", "+Na:1:0.15", "+NH4:1:0.15", "+K:1:0.05", "-H2O:0:0.15"]`;
   probabilities of charged adducts must sum to 1), `find_iso()`, `find_ms2()`.
   `find_iso()` is the canonical name; do not use `find_isotopes`.
5. Identification: see *Identification* below.
6. Inspect with `info()`, `plot_2d()`, `plot_features_stats()`,
   `plot_dda_stats()`, `plot_tic()`, `plot_bpc()`, `plot_chrom(...)`, then
   `save()` and export (`export_excel()`, `export_csv()`, `export_mgf()`,
   `export_mztab()`, `export_features()`, `export_network()`,
   `export_history()`, `export_acquisition()`).

To compare two processed samples: `s1.features_compare(s2, mz_tol=0.005,
rt_tol=10, selection="sample" | "common" | "reference")` and
`s1.plot_comparison(s2)` (*Wiki: Tutorial-Compare-Two-Samples*).

### Multi-sample `Study`

(*Wiki: Tutorial-Study-Analysis*)

1. `study = masster.Study(folder="out")`, then `add("raw/*.wiff")` (folder or
   glob; raw files or `.sample5`), `add_sample(...)`, or load a `.study5`
   (`masster.Study("x.study5")` or `study.load(...)`). `add()` orders
   `samples_df` by `sample_timestamp` into `sample_sequence` and assigns colors
   (`set_samples_color(by="sample_type", palette=...)` is canonical; there is
   no `set_sample_color`). Set sample metadata (`sample_type`, `sample_group`,
   `sample_batch`) with `metadata_import(df_or_csv)` or a
   `samples_metadata.csv`; the study-level QCs depend on `sample_type`.
2. Optionally pre-filter sample features. `Study.features_filter` takes **only**
   a selection result:
   `study.features_filter(study.features_select(qc_prominence_sc=2.0))`.
3. `align()`. Defaults: `algorithm="kd"`, `rt_tol=5.0` s, `mz_max_diff=0.01`
   Da. Check with `plot_alignment()` / `plot_rt_correction()`.
4. `merge()` creates `consensus_df`. Defaults: `method="qt"`, `min_samples=2`,
   `rt_tol=5.0` s, `mz_tol=0.05` Da, `pull_orphans="ms2"`. Methods: `"qt"`
   (accurate, default), `"kd"` (fast), `"kd_chunked"` / `"qt_chunked"`
   (memory-bounded, for very large studies; `chunk_size=`, `threads=`),
   `"greedy"`. `pull_orphans` recovers MS2 for orphan consensus features from
   the `.sample5` MS2 catalogues (skipping DIA/ZTScan runs).
5. `fill()` (gap filling from raw EICs; defaults `min_samples_rel=0.0`,
   `min_samples_abs=5`, `mz_tol=0.05` Da, `rt_tol=10.0` s), then `integrate()`.
   Study quantification is the **EIC area** of each feature (`chrom_area`),
   not the peak-picking height. `integrate(boundary_refine="area")` widens
   windows that cut off signal.
6. `consensus_qualify()` recomputes window QCs, computes the study QCs and
   assigns `stars` (see *Quality control*). Filter with
   `study.consensus_filter(study.consensus_select(...))` or
   `study.consensus_filter(oddity=0.5)`; `consensus_filter` accepts no other
   criteria directly.
7. Optional: `normalise(method=...)` with `"sample-quantile"`, `"sample-pqn"`,
   `"sample-mean"`, `"sample-median"`, `"sequence-movmedian"`,
   `"sequence-movmean"`, `"sequence-loess"`, `"sequence-lowess"`,
   `"sequence-qcsvr"` (QC-based drift correction, uses `sample_type == "qc"`),
   `"batch-combat"`, `"batch-median"`, `"batch-mean"` (uses `sample_batch`);
   `method=None` resets. It writes `chrom_area_norm`.
8. Optional: `find_ms2()` and identification (below).
9. Inspect with `info()`, `dashboard()`, `plot_consensus_2d()`,
   `plot_samples_2d()`, `plot_samples_pca()`, `plot_samples_umap()`,
   `plot_heatmap()`, `plot_volcano()`, `plot_consensus_stats()`,
   `plot_features_stats()`, `plot_tic()`, `plot_bpc()`, `plot_eic(mz=...)`,
   `plot_chrom(uids=...)`. Get the samples x features matrix with
   `get_consensus_matrix(quant="chrom_area")`.
10. `save()` and export: `export_excel()`, `export_parquet()`, `export_csv()`,
    `export_mgf()`, `export_ms2()`, `export_mztab()`, `export_network()`,
    `export_history()`, `export_acquisition()`, `export_lib()`.

Check each step with `validate_workflow()`, because valid alternatives exist,
such as loading a partially processed object from disk.

### Dashboard

`study.dashboard()` serves an interactive browser UI on `127.0.0.1`, first
free port from 8050 (*Wiki: Tutorial-Dashboard*). With the default
`freeze=True` it **blocks** the Python session until the user closes it
(`blocking=` is a deprecated alias), so do not call it from unattended
automation. Integration boundaries can be edited per consensus feature or per
sample in the Quant tab. **Return and exit** writes the edits back into the
`study` object; **Exit w/o saving** discards them; Ctrl-C loses them. Advise
"Save to new file" while curating so the original `.study5` stays untouched.

## Identification

(*Wiki: Tutorial-Identification*)

- **MS1 (+RT) matching**: `lib_load("hsapiens" | "lib.csv" | ...)` then
  `identify()`. Library `rt` is in seconds and tightens matches.
- **MS1/MS2 spectral matching**: load a library with spectra
  (`lib_load("lib.msp")`, `.mgf`, `.lib3`, `.lib5`; `study.import_mgf()` also
  exists) then `identify2()`. Parameters: `by_ms2="all" | "orphans" | None`
  (default `"all"`), `by_ms1="orphans" | "all" | None` (default `None`; runs
  after MS2), `min_cosine_score`, `metric="cosine" | "modified-cosine" |
  "combo"`, `mz_tol` (Da), `mz_tolerance_ms1` (Da), `keep`, `ms2_selection`.
  `mslevel`, `ms1_target`, `ms2_target`, and `only_orphans` are deprecated
  aliases: do not use them in new code. Library rows whose `lib_source`
  contains `tima` or `lipidoracle` are ignored by `identify2`.
- **External MS2 tools**: export `consensus.csv` and `consensus.mgf` (the
  Wizard does this), run the tool, then `import_tima(folder_or_zip)` (TIMA) or
  `import_oracle(...)` (LipidOracle).
- **Managing results**: `get_id()` returns `id_df` joined with library columns
  (filter it with Polars); `lib_select()` / `lib_filter()` select or reduce the
  library; `lib_shrink()` keeps only matched entries; `lib_compare()`;
  `id_update()` refreshes the `id_top_*` summary columns; `id_reset()` clears
  identifications. There is no `id_select` / `id_filter`.
- `export_lib(filename, orphans=False, rt_from_id=True)` writes matched
  entries with experimental RT (seconds) for reuse in later studies.

## Specialised workflows

### MS2 export (MGF)

(*Wiki: Tutorial-MS2-and-MGF*) `export_mgf(filename, selection="best" | "all",
merge=False, deisotope=True, clean=None, inty_min=..., precursor_trim=-5.0,
centroid=True)`. `"best"` gives one spectrum per feature (per energy with
`split_energy=True`); `"all"` exports every linked scan, `merge=True` combines
them. Keep `*_uid` fields to link results back.

### SCIEX ZTScan (DIA)

(*Wiki: Tutorial-Processing-ZTScan-data*)

1. `Sample(filename, type="ztscan")`, then the usual `find_features()`,
   `find_adducts()`, `find_iso()`, and `find_ms2()`. `find_ms2()` scores every
   MS2 fragment: `eic_corr` (co-elution with the precursor EIC) and `q1_ratio`
   (triangular Q1 transmission profile).
2. Filter fragments only at export:
   `export_mgf(..., q1_ratio_min=0.3, eic_corr_min=0.3)`. Strict `eic_corr`
   cutoffs remove class-diagnostic fragments that elute as plateaus (e.g. the
   184.07 PC fragment), so combine both metrics and test cutoffs.
3. For a study, use the Wizard and edit `1_processing.py`: add `type="ztscan"`
   to the `sample.load(...)` calls and the cutoffs to `study.export_mgf(...)`.
4. Diagnostic plots: `plot_ms2_eic()`, `plot_ms2_q1()`.

### Stable-isotope tracing

(*Wiki: Tutorial-Tracing-Studies*) Targeted and library-driven; works on a
`Sample` or a `Study`:

```python
s.lib_load("targets.csv", iso="13C")   # adds M0..Mn per compound, shared quant_group
s.lib_filter(adduct=["[M+H]+", "[M-H]-"])
s.consensus_reset()                     # Study: drop untargeted consensus features first
s.lib_to_consensus()                    # Study; on a Sample use s.lib_to_features()
s.identify()
s.fill()
s.integrate(by_group=True)              # same RT window (from iso=0) for every isotopologue
s.plot_mdv()                            # Study: plot_mdv(compound="name" or cmpd_id)
s.plot_mdv_error()                      # deviation from natural abundance (unlabelled QC)
s.export_excel()
```

`lib_to_consensus()` / `lib_to_features()` reuse matching existing rows and
append the rest, so start from an empty table: `consensus_reset()` on a Study,
and a freshly loaded Sample on which `find_features()` was not run. Other
labels: `"15N"`, `"2H"`, `"18O"`. The target CSV needs `name`,
`formula`, `rt` (seconds) and a consistent `cmpd_id`. Always use
`by_group=True` before computing fractional labelling.

## Quality control (`qc_*` columns)

(*Wiki: Quality-Controls*) QC values are **relative indicators for ranking and
filtering, not probabilities**; good cutoffs depend on the chromatography, so
look at the distributions first. Null means undefined and is skipped by
averages and filters.

- **Peak shape** (`features_df`, consensus means): `qc_coherence` (one clean
  maximum; low = noisy/split), `qc_sanity` (rises then falls, balanced
  boundaries), `qc_gaussianity` (correlation with a bi-Gaussian),
  `qc_prominence_sc` (local signal-to-noise; >2 is the usual floor).
- **Integration window**: `qc_area_diff_10`, `qc_area_diff_20` and the
  `_left_`/`_right_` variants: relative area gained by widening the window
  (approx. 0 = good; the side variants tell which boundary is too tight).
  `consensus_df` uses `*_mean` suffixes. In a Study, `integrate()` recomputes
  shape and window QCs on the integrated window.
- **Reproducibility** (`consensus_df`, from `consensus_qualify()`):
  `number_samples`, `number_ms2`, `qc_cv` (RSD of area in `qc` samples, or
  `qc`+`sample` without QCs), `qc_dratio` (SD(qc)/SD(sample); < 0.5 is a common
  cutoff), `qc_drift` (signed relative QC area change across
  `sample_sequence`; needs >= 3 QCs), `qc_to_blank` (approx. 1 means present in
  blanks).
- **MS2**: `ms2_prec_purity` (share of isolation-window signal from the
  precursor and its isotopes; low = chimeric spectrum).
- **Oddity**: `qc_oddity` (0-1) and `qc_oddity_reason`. On `consensus_df` it
  flags a bad shape; on `Study.features_df` it flags a peak that differs from
  its siblings in other samples. `>= 0.5` means at least one metric is clearly
  bad.
- **`stars`** (0-4): +1 if all enabled QC gates pass, then +1 for an MS1 and +2
  for an MS2 identification. Default gates of `consensus_qualify()`:
  `coherence_min=0.3`, `area_diff_max=0.3`, `area_diff_side_max=0.2`; off by
  default: `sanity_min`, `prominence_scaled_min`, `samples_min` (a float in
  [0, 1] is a fraction of samples), `cv_max`.

Legacy `chrom_*` and `oddity` columns are renamed when older files load, and
retired columns (`qc_quality`, `qc_prominence`, `qc_height_scaled`, 50% area
diffs) are dropped. Always use the canonical `qc_*` names in new code.

## Reading results

(*Wiki: Tutorial-Interpret-Results*, *Wiki: Reference-Study-XLSX*) A Wizard
run leaves `study.xlsx` (`study.export_excel()`; sheets include `samples`,
`consensus`, `identification`, `gaps` (1 = detected, 0 = not detected),
`area`, `area_normalized`, `matrix`, `history`, and `diff`; choose with
`worksheets=[...]`), `consensus.csv` (`export_csv()`), `consensus.mgf`
(`export_mgf()`), the `.study5`, and the scripts. Check sample
counts, `sample_type`, and outliers in `samples` before interpreting
`consensus`.

## Parameters and safety

Inspect parameter contracts before changing them:

```python
masster.describe_parameters(sample)
masster.validate_parameters("find_features_defaults", {"noise": 100})
```

Workflow methods (`find_features`, `align`, `merge`, `fill`, `integrate`,
`identify2`, `export_mgf`, ...) take `**kwargs`, so read their parameters from
the docstring: `help(study.merge)`, `study.merge?` in Jupyter, or hover in
marimo. It lists the key parameters first and then every parameter with its
type and default (generated from the `*_defaults` class, so it is always
current). Pass them as keyword arguments or as a ready-made
`merge_defaults(...)` via `params=`.

Prefer documented public methods. Preserve existing `history`, stable IDs, and
table columns. Do not overwrite raw data, delete result tables, or force
alignment/merge state to bypass validation unless the user explicitly requests
a destructive repair and its target is verified. `features_filter`,
`consensus_filter`, and `lib_filter` modify the object in place; `*_select`
returns a DataFrame and changes nothing.

Plots open interactively; pass `filename="x.html"` (or `.png` / `.svg`, which
need extra export dependencies) to save. Colormaps come from the `cmap`
catalogue; append `_r` to reverse (*Wiki: Visualization*).

## Programmatic agent tools

Use the small `masster.agent` namespace when an agent is called from code:

```python
report = masster.agent.inspect(sample)
readiness = masster.agent.check(sample, "find_iso")
result = masster.agent.execute(sample, "find_iso")
catalog = masster.agent.tool_catalog(sample)
```

`inspect()` and `check()` are read-only. `execute()` is explicit and only
dispatches allowlisted operations (`Sample`: `find_features`, `find_iso`,
`find_adducts`, `find_ms2`, `identify`; `Study`: `align`, `merge`, `fill`,
`integrate`, `find_ms2`, `identify`) after a successful preflight. It does not
expose arbitrary methods, exports, or filesystem operations. See the examples
in `examples/agent/`.

## Public distribution and version matching

The public distribution publishes this guide, the portable skill, examples,
and `agent-manifest.json` together as a versioned agent bundle. Before using a
bundle, compare `agent-manifest.json["masster_version"]` with
`masster.__version__`. Use the release-matched bundle for reproducible or
offline agent environments.
