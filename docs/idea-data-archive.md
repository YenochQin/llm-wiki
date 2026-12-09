# Archiving data from an idea

Use this workflow to store the designs, results and stage conclusions produced by the [exp skill](../skills/exp/SKILL.md) for an existing idea. To develop a new objective, use [ideate](../skills/ideate/SKILL.md). An explicit read-only request takes precedence.

## Start or resume implementation

1. Resolve the idea page and its records on this machine before accessing them. For example, replace `my-idea` with the actual slug:

   ```sh
   uv run python -X utf8 tools/resolve_path_alias.py '@directory/wiki/ideas/my-idea.md' '@exp/my-idea/'
   ```

   In conversation, `@exp/<slug>/` opens the idea's `index.md` if present. A suffix selects a stage or report directly. Read the idea's dated final objective, the index and the relevant prior design/results before inspecting new outputs. For an existing flat index, follow its recorded paths. If the index is absent, check for existing records before concluding this is the first test.
2. On the user's instruction to begin implementation, create the same-slug directory, its index, and one directory per agreed stage, e.g. `01-baseline/` and `02-model-comparison/`. Use a stable two-digit ordinal and descriptive lowercase slug. Record the stage ID, milestone, completion evidence and current status in the index. Link the idea and index in both directions and set a proposed idea to `in_progress` once the implementation record exists. Start from an existing index in place, preserving its prediction rows and working links. Proposal creation alone does not start implementation.
3. Keep stage IDs stable when stages are deferred or additional stages are agreed. The index carries the stage map across computers, including stages whose empty directories have not synced. At an authorized write, create a missing stage directory as needed. Reuse existing records on retry. Preserve earlier reports in their recorded locations.

Keep the idea link and objective revision at the top of `index.md`. Above the existing prediction assessment rows, use these columns for the stage map and test register:

```markdown
| Stage ID · purpose | Milestone · completion evidence | Status |
|---|---|---|

| Prediction ID · stage | Design date · report link | Status · latest assessment |
|---|---|---|
```

## Experiment document slugs

Compose the test slug as `<subject>-<factor-or-comparison>-<observable>`. Use readable lowercase English words separated by hyphens. Identify the system studied, the condition varied or compared, and what was measured. Conventional symbols such as `3p` can qualify a spelled-out factor. Expand opaque abbreviations and retain all three parts even in long names.

- An idea's report uses `@exp/<idea-slug>/<NN-stage>/YYYY-MM-DD-<test-slug>.md`. Use the local design date, or the analysis date for an exploratory historical record with no known design date. A formal experiment page uses the same semantic slug at `@experiment-root/<test-slug>.md`, with that stem in its YAML `slug`.
- For example, `2026-12-09-neutral-zinc-3p-core-correlation-excitation-energies.md` identifies the system, subshell correlation and observable. A test of the fine-structure intervals under that change ends in `fine-structure-intervals.md`. Names such as `zn-cv-as6`, `test-02` and `run-a7f3` omit the scientific question.
- Check the index and destination before writing. Reuse the indexed report for the same design, including repeats and corrections. For a distinct design, name its distinguishing control, model, population or observable and link its predecessor when applicable. If the difference is unknown, resolve it before creating another report. Never disambiguate experiment documents with random codes, UUIDs, hashes, timestamps or arbitrary counters. Stage ordinals express ordering, and batch IDs and file hashes belong in the evidence record.

## Record a test before and after execution

- **Before execution.** Apply the [goal check](../skills/idea-check/SKILL.md) to the proposed design. In the stage directory create the [named report](#experiment-document-slugs) from the [test report template](templates/idea-test-report.md). Link it from the index with its stage, prediction ID and planned status. Save the prediction and decision criteria discussed with the user before the external run. Reserve the dated results section for observations.
- **On return.** Open the indexed report first. During analysis of a supplied completed run directory, move its files into the canonical batch as described under [Storage and identity](#storage-and-identity). Use the existing batch on retry. Honor requests for a read-only assessment or to keep the source in place. Check the actual batch, units, reference, conditions and any deviations from the design. Append dated observations and assessment to that same report, update its status and the corresponding index entry, and run the goal check again before choosing the next test. Keep the pre-run design intact. Append corrections with their basis. Give a changed design its own report linked to the predecessor. For historical data without a recoverable prediction, mark the record exploratory and date the analysis honestly.
- **Across computers.** Share the idea page, index, stage reports and their selected vault attachments. A path alias resolves a local copy. Keep the measured or calculated values, units, reference, batch ID, uncertainty (or unknown) and key conditions in the report itself so another computer can use the result. Cite previous verified reports as historical evidence. If a new comparison requires an absent original, identify the machine/batch and smallest missing file, qualify that comparison and finish the supported local analysis. New full calculations are run by the user.
- **Files and links.** Use a sibling `<report-stem>/` for selected attachments and relative links from the report. Store the originating machine and path as plain text, with hashes for selected files. Resolve every local link within the vault. Keep `@exp/…` as a conversation/CLI address or inline code, and use resolving document-relative links for saved navigation. Stage reports support the idea. A formal experiment with a target claim keeps its existing page and graph identity; cross-link its supporting report.

## Decide what belongs to the idea

Identify the prediction or exploratory question, the actual observable, the comparison conditions and what the files can establish. Open the relevant inputs and outputs and inspect their contents. A historical folder name, a wiki citation and a successful program exit establish no scientific relevance on their own.

For each file or coherent group, record a short reason for one of these decisions:

- **Preserve evidence** when an observation, failed control, original prediction, input or analysis step is relevant and would otherwise be lost or become unverifiable. Keep the dependencies needed to interpret or reproduce that observation. State the limits of any diagnostic that only tests an intermediate quantity.
- **Reference an existing source** when a maintained run already holds the verified bytes. Record its location, SHA-256, role and model or batch. Use a data-root-relative path for material in the archive and plain-text provenance for other locations outside the vault. Check the members of existing archives when comparing with a run directory. A portable report may still need a selected evidence copy in the vault.
- **Extract context** when a mixed session note contains a unique prediction, model restriction or failed comparison. Retain that passage with its source locator. Keep plans, literature excerpts and regenerable figures in their appropriate locations.
- **Defer** when the data's identity or relevance is unresolved. Preserve potentially unique originals in place during review. Missing error bars or disagreement with a prediction can themselves be important limitations to record.

If verified references cover the batch, the prediction index can cite those sources without creating another copy. Reviewing a historical reference does not move it. A completed run directory supplied for returned-data analysis is an archive input. Inventory all of it, preserve original names as provenance and record how each file is retained or referenced.

## Storage and identity

1. Identify the existing `wiki/ideas/<slug>.md` and the result's source. Resolve `@exp/<slug>` (also `@idea-experiments/<slug>`) when accessing the prediction index. The alias uses the configured experiment directory under `[wiki].root_dir`. Resolve `@idea-data/<slug>` before reading or writing the data archive. An index that references verified originals elsewhere can be updated with the archive disabled. If several ideas fit and the originating idea is unclear, ask which owns the data.
2. Assign a stable batch ID, such as `2026-11-05-zn-841-as6`. Preserve the original observations, inputs, units, program/instrument version and model or calibration. For returned runs, group files under the batch by role, such as `data/`, `config/` and `logs/`. When the user requests the original layout, retain the entire named run directory inside the batch, including hidden files. Keep the original location, filename and SHA-256 in the provenance record. Use a descriptive filename prefix when runs have the same filename. Include a dated source note with the prediction as it stood before seeing the results, when available. Identify unavailable inputs explicitly. Keep any relative paths required by a self-contained reproduction bundle inside that bundle.
3. To publish a newly arranged batch, pass its staging directory to `uv run python -X utf8 tools/archive_idea_batch.py <idea-slug> <batch-id> <source-directory>`. The tool copies its entire input directly under `@idea-data/<slug>/batches/<batch-id>/` and writes `manifest.json` at the batch root. Put any source manifest in a subdirectory. The tool verifies file integrity and preserves the staged relative paths. A retry with identical files verifies the existing batch, including historical batches with a `files/` wrapper. New observations or changed evidence require a new version with the previous batch ID, processing steps, exclusions and reason for the change. For an existing batch undergoing a layout change, keep its ID and migrate in place. On the same filesystem, a directory rename can preserve an entire run tree. Across filesystems or when reorganizing, the archive helper performs the copy phase. Verify every source file against its final locator and SHA-256, including files reused from existing evidence. Update the manifest, catalogs, report links and vault-side inventories. Only then remove verified source copies, redundant earlier archive copies and empty directories. Preserve unique files and analysis products; if verification fails, retain the recoverable copies and report the mismatch. Retain anomalous observations and record the independent backup location or mark it unverified.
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

For new tests, use the stage report for expanded results and link it from each applicable index row. A historical batch can stay indexed directly when existing verified records cover it. Historical imports may retain their source directory layout and use a migration-date batch ID; label the original observation dates, missing dependencies and unavailable prior predictions separately.

An index records observations for its idea. A formal experiment entity with a target claim continues to use the experiment page template and its documented graph identity. A session-stage snapshot remains a separate user-triggered operation.

Methodological references: [Wilson et al., Good enough practices in scientific computing](https://doi.org/10.1371/journal.pcbi.1005510) and [Center for Open Science, Preregistration](https://www.cos.io/initiatives/prereg).
