# Archiving data from an idea

Use this workflow when a conversation reads new results or reviews historical material for an existing wiki idea. Assess the material before creating an archive or moving files. Apply the same selection criteria to supporting, contrary and inconclusive observations. An explicit read-only request takes precedence.

## Decide what belongs to the idea

Identify the prediction or exploratory question, the actual observable, the comparison conditions and what the files can establish. Open the relevant inputs and outputs and inspect their contents. A historical folder name, a wiki citation and a successful program exit establish no scientific relevance on their own.

For each file or coherent group, record a short reason for one of these decisions:

- **Preserve evidence** when an observation, failed control, original prediction, input or analysis step is relevant and would otherwise be lost or become unverifiable. Keep the dependencies needed to interpret or reproduce that observation. State the limits of any diagnostic that only tests an intermediate quantity.
- **Reference an existing source** when a maintained run already holds the verified bytes. Record its location, SHA-256, role and model or batch. Use a data-root-relative path for material in the archive and plain-text provenance for other locations outside the vault. Check the members of existing archives when comparing with a run directory. A portable report may still need a selected evidence copy in the vault.
- **Extract context** when a mixed session note contains a unique prediction, model restriction or failed comparison. Retain that passage with its source locator. Keep plans, literature excerpts and regenerable figures in their appropriate locations.
- **Defer** when the data's identity or relevance is unresolved. Preserve potentially unique originals in place during review. Missing error bars or disagreement with a prediction can themselves be important limitations to record.

If verified references cover the batch, the prediction index can cite those sources without creating another copy. A historical tree qualifies for whole-directory import only when the review establishes a reason to preserve the entire tree. A review alone does not authorize removal of the source.

## Storage and identity

1. Identify the existing `wiki/ideas/<slug>.md` and the result's source. Resolve `@idea-experiments/<slug>` when accessing the prediction index. The alias uses the enabled experiment directory under `[wiki].root_dir`. Resolve `@idea-data/<slug>` before reading or writing the data archive. An index that references verified originals elsewhere can be updated with the archive disabled. If several ideas fit and the originating idea is unclear, ask which owns the data. Create the experiment subdirectory only with its first real record.
2. Assign a stable batch ID, such as `2026-11-05-zn-841-as6`. Preserve the original observations, inputs, units, program/instrument version, model or calibration and original filenames. Include a dated source note with original locations and the prediction as it stood before seeing the results, when available. For data supplied as text, preserve the supplied data and its provenance. Identify unavailable inputs explicitly. For files spread across runs, stage only the files belonging to the batch, preserving distinct relative paths and recording where they came from.
3. When the review calls for a copy, stage the selected files and their dependencies and pass that directory to `uv run python -X utf8 tools/archive_idea_batch.py <idea-slug> <batch-id> <source-directory>`. The tool copies its entire input and verifies file integrity. It cannot select scientifically relevant material. It stores files with their relative paths and a SHA-256 manifest under `@idea-data/<slug>/batches/<batch-id>/`. A retry with identical files verifies the existing batch. A change requires a new version with the previous batch ID, processing steps, exclusions and reason for the change. Retain anomalous observations. Keep the original and an independent backup; record the backup location or mark it unverified.
4. Use a single `@idea-experiments/<slug>/index.md` as the prediction index. Link the idea and index to each other when first created. A batch can occur on several rows, and one prediction can reference several batches. Append dated assessments and link each revision to its predecessor. Write the assessment after verifying that its referenced or archived inputs are retrievable. A retry after an interrupted import should finish the missing index row without duplicating completed rows. Copy any externally stored files needed as clickable evidence into the report directory, record their original relative paths and hashes, and use vault-contained links. Reference the full external batch by its plain-text alias, batch ID and manifest.

## Assess each prediction

| Record | What to enter |
|---|---|
| Prediction before inspection | Idea revision/date and prediction ID, original wording, conditions, comparator, direction and any pre-existing numerical threshold. Preserve the original text or a versioned copy. If no prior prediction can be recovered, label the analysis exploratory. |
| Fitness for comparison | Object, units, reference, control and processing. For measurements record calibration and batch differences. For calculations record actual inputs, matched states, convergence evidence and sensitivity to parameters and approximations. Identify tuning, held-out and independent data. |
| Observations | Per object or condition, give the reference and observed value, signed difference, uncertainty or bound and its basis. State which uncertainties are unknown or correlated. Retain exceptions alongside any aggregate. |
| Interpretation | Record support, contradiction, mixed results or inconclusive evidence for the specified prediction and conditions. Separate implementation error, insufficient precision and reproducible deviation. Give competing explanations and the condition under which their predictions differ. |
| Revisions and evidence | Record batch ID, archive member, figure/table or script version, scope, and the open discriminating test. A correction preserves the original result, affected cases and corrected version. Keep dated H1 intact when adding H2. Cite the observation motivating H2 and specify a future result that would challenge it. Evaluate H2 on new or previously held-out data. |

Use one row per prediction, batch and condition in the index:

```markdown
| Idea revision · prediction | Batch · condition · comparator | Observed change · uncertainty | Assessment · scope | Evidence · next discriminating test |
|---|---|---|---|---|
```

A batch report expands only the rows that need explanation. Give the original expectation, comparison conditions, results by object, uncertainty and deviations, then the strongest conclusion the evidence permits. State which mechanism remains open. Historical imports may retain their source directory layout and use a migration-date batch ID; label the original observation dates, missing dependencies and unavailable prior predictions separately.

An index records observations for its idea. A formal experiment entity with a target claim continues to use the experiment page template and its documented graph identity. A session-stage snapshot remains a separate user-triggered operation.

Methodological references: [Wilson et al., Good enough practices in scientific computing](https://doi.org/10.1371/journal.pcbi.1005510) and [Center for Open Science, Preregistration](https://www.cos.io/initiatives/prereg).
