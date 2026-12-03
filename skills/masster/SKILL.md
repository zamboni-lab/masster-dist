---
name: masster
description: Use when working with MASSter LC-MS(/MS) analyses, including Sample, Study, or Wizard workflows, feature detection, alignment, consensus merging, gap filling, integration, normalisation, quality control (qc_* columns, consensus_qualify, stars), adducts, isotopes, MS2/MGF export, SCIEX ZTScan DIA, stable-isotope tracing, compound identification (identify, identify2, TIMA, LipidOracle, .lib3/.lib5 libraries), the study dashboard, .sample5/.study5 files, semantic schemas, validation, or automation. Read the guide before choosing operations or parameters.
---

# MASSter

Read [the MASSter Agent Guide](../../docs/agent/masster-agent-guide.md) before
working with MASSter objects or APIs. The user manual is the wiki at
<https://github.com/zamboni-lab/masster-dist/wiki>; it has known errors, so
prefer the guide and `help(...)` where they disagree.

## Key rules

- **Public namespace**: Use `masster` (`Sample`, `Study`, `Wizard`, `Lib`,
  `Spectrum`, `Chromatogram`, `masster.agent`, and the top-level `describe_*` /
  `validate_*` schema helpers). Never call private `_` methods.
- **Preflight first**: Inspect `Sample` and `Study` state with
  `describe_state()`, `describe_workflow()`, `validate_state()`, and
  `validate_workflow()` (or `masster.agent.inspect()` / `masster.agent.check()`)
  before running state-changing operations.
- **Inputs** (public build): `.wiff` and `.raw` on Windows only; `.mzML` /
  `.mz5` anywhere (profile mode preferred); `.sample5` / `.study5`. Bruker or
  Agilent `.d` and `.wiff2` are not supported: convert with ProteoWizard.
  ZTScan: `Sample(file, type="ztscan")`.
- **Canonical workflow & method names**:
  - `Wizard` (preferred for batches): `create_scripts()` (writes
    `1_processing.py`, `2_annotation.py`, `3_analysis.py`, `pyproject.toml`;
    keeps existing scripts) -> `test_only()`, `test_and_run()`, or
    `run(skip_study=...)`.
  - `Sample`: `load()` -> `find_features(noise=, chrom_fwhm=, chrom_peak_snr=)`
    -> optional `features_filter()` -> `find_adducts()`, `find_iso()` (not
    `find_isotopes`), `find_ms2()` -> `lib_load()` + `identify()` /
    `identify2()` (or `import_tima()` / `import_oracle()`) -> `save()` /
    export -> `close()`.
  - `Study`: `add()` / `add_sample()` / `load()` -> `metadata_import()`
    (`sample_type` drives the QCs) -> optional
    `features_filter(features_select(...))` -> `align()` -> `merge()` ->
    `fill()` -> `integrate()` -> `consensus_qualify()` -> optional
    `consensus_filter()`, `normalise()` -> `find_ms2()` -> identification ->
    `save()` / export. Use `set_samples_color()`, `plot_features_stats()`,
    `plot_samples_pca()`, `plot_consensus_2d()`; `set_sample_color`,
    `plot_pca`, `plot_consensus`, `id_select`, and `id_filter` do not exist.
  - Tracing: `lib_load(csv, iso="13C")` -> `lib_filter(adduct=[...])` ->
    `consensus_reset()` + `lib_to_consensus()` (Study) / `lib_to_features()`
    on a Sample without detected features -> `identify()`
    -> `fill()` -> `integrate(by_group=True)` -> `plot_mdv()`.
- **identify2**: use `by_ms2=` / `by_ms1=`, `min_cosine_score=`, `metric=`,
  `mz_tol=`; `mslevel`, `ms1_target`, `ms2_target`, `only_orphans` are
  deprecated.
- **Filters**: `*_select()` returns a DataFrame; `*_filter()` modifies the
  object. `Study.features_filter` takes only a `features_select()` result and
  `Study.consensus_filter` takes a selection or `oddity=`.
- **Blocking calls**: `study.dashboard()` blocks until the user closes it; do
  not use it in unattended runs. Edits survive only via "Return and exit" or
  a save button.
- **Storage & libraries**: `.sample5` / `.study5` are v4.0 SQLite; legacy HDF5
  loads transparently. `study.save()` appends a timestamp unless
  `add_timestamp=False`. `lib_load()` takes built-in models (`"hsapiens"`,
  `"scerevisiae"`, `"ecoli"`, `"core"`, `"aa"`, `"chebi"`), `.csv`, `.json`,
  `.msp`, `.mgf`, `.lib3`, `.lib5`.
- **QC columns**: Use canonical `qc_*` names (`qc_coherence`, `qc_sanity`,
  `qc_gaussianity`, `qc_prominence_sc`, `qc_area_diff_10`, `qc_area_diff_20`
  and `_left_`/`_right_` variants, `qc_oddity`, `qc_oddity_reason`, `qc_cv`,
  `qc_to_blank`, `qc_dratio`, `qc_drift`, `ms2_prec_purity`, and `stars`).
  They are relative indicators, not probabilities. Legacy `chrom_*` names are
  renamed on load; retired columns (`qc_quality`, `qc_prominence`,
  `qc_height_scaled`, 50% area diffs) are dropped.
- **Units**: `mz` is in Da; `rt` in `features_df` and `consensus_df` is in
  minutes; library `rt`, `id_df.rt_delta`, `chrom_fwhm`, and `rt_tol`
  parameters are in seconds.
- **Parameters**: Workflow methods take `**kwargs`. `help(study.merge)` (or `?` in
  Jupyter, hover in marimo) shows the key parameters first, then every parameter
  with type and default, generated from the matching `*_defaults` class. Use it
  instead of guessing names or defaults.
