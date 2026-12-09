---
name: exp
description: Design tests for an existing idea, analyze experimental or calculation results, archive test evidence, or synthesize findings for a stage decision.
---

# Design and assess research experiments

Start with the referenced idea, stage, indexed report, or target claim. For an idea, resolve its page and index as described in the [implementation workflow](../../docs/idea-data-archive.md#start-or-resume-implementation). When the user limits the assessment to supplied data, use the supplied design and values, identify their provenance and qualify any judgment that needs the index or original outputs. For a formal claim-linked experiment, use the [experiment page contract](../../docs/runtime-page-templates.en.md#experiment-rootexperiment-slugmd) and its existing evidence links. If the user is still choosing a research objective, use [ideate](../ideate/SKILL.md).

Follow the branch the user asks for. Give discussion, analysis and alignment judgments in the conversation. For a returned calculation directory, archive it during analysis and record its verified location in the existing report and index. Honor explicit read-only or keep-in-place requests. The user runs the experiment externally.

## Design a test

1. State the question this test must answer and the decision that depends on it. Tie both to the dated objective and current milestone, or to the target claim. Check the prior reports for a comparison that already answers it.
2. Specify the objects, baseline, varied factor, fixed conditions and observable. Define how the supplied outputs will yield the comparison, including units, reference, and the precision needed to distinguish outcomes. Record a numerical cutoff only when agreed or sourced. Identify confounding differences and the inputs and outputs needed to check them.
3. State the prediction before inspecting results. Say what would support it, contradict it, or leave the question open, and what each outcome changes. Apply [idea-check](../idea-check/SKILL.md) for an idea-linked test. For a new idea-stage report use the [test report template](../../docs/templates/idea-test-report.md). For a new formal experiment use the [claim-linked template](../../docs/templates/experiment-template.md). Both use the [experiment slug convention](../../docs/idea-data-archive.md#experiment-document-slugs).

## Analyze returned data

1. Read the original design and identify the actual inputs, outputs, batch and conditions. When the user supplies a completed run directory for analysis, [move it into its batch](#archive-test-evidence) in this task. If it is already archived, verify and use the existing batch. Describe what ran and any deviations. For historical data without a recoverable prediction, date the analysis and label the question exploratory.
2. Match objects, units, references and controls before computing differences. State the sign convention, uncertainty or available bound, and evidence locator for each comparison. Retain exceptions and identify which comparisons missing or incompatible inputs prevent. Distinguish inspected observations from historical report values.
3. Assess each prediction under its recorded criteria. Explain what the evidence establishes, competing explanations, and what remains unresolved. For an idea-linked test, apply the goal check to the result. For a requested save, append the dated analysis and decision to the original report or formal page and update any affected prediction rows. A repeat under the same design adds a batch. Preserve the original design and earlier assessments.

## Archive test evidence

For returned-run analysis or an archive request, compare the run inventory with the experiment index, batch manifests and archive members. Use the [batch migration procedure](../../docs/idea-data-archive.md#storage-and-identity). Record the original paths, new locators and SHA-256 hashes before retiring the source. The verified batch becomes the canonical copy.

Arrange the staging directory to match the final batch root at `@idea-data/<idea-slug>/batches/<batch-id>/`. Stage the category directories and provenance files. The archive tool writes `manifest.json` at the destination.

```text
<batch-id>/
├── data/             # outputs, wavefunctions, coefficients, descriptors and their headers
├── config/           # calculation inputs and configuration files
├── logs/             # solver and generation logs
├── analysis/         # optional replay files or a self-contained replay bundle
├── manifest.json     # generated SHA-256 inventory
├── source-files.tsv  # original paths, archive locations and SHA-256 checksums
└── source-note.txt   # run identity, scope and provenance
```

Organize files by role by default, for example calculation outputs in `data/`, parameters in `config/` and solver logs in `logs/`. Create only directories with contents. Resolve filename collisions with a condition or stage prefix and keep paired descriptors and headers together. When the user requests the original structure, move the entire directory under the batch with its original name, hidden files and subdirectories. Preserve paths required by replay tools or update those tools to read the archived layout.

For a layout-only migration, retain the batch ID. Verify the manifest and source-to-archive mappings, update the data index, experiment index, report and any vault copies of the manifest, then remove verified duplicate copies and the vacated source directory. Preserve unique analysis files and unrelated contents. On retry, use the recorded hashes to finish verification or cleanup. Check that the final locators resolve and bundled replay tools read their archived inputs.

## Synthesize tests

Identify the reports, batches, objective revision and milestone covered. Group comparable findings by prediction and condition. Trace each conclusion to its reports, identify reused batches, and account for contradictory, negative and inconclusive outcomes. Explain any limit on combining values across methods or conditions.

Conclude with the evidence for meeting or missing the milestone, what remains unknown, and the decision to continue, redesign, defer or stop. Name a discriminating next test only when an open decision needs one. When recording a summary, append the dated conclusion to the test report for one test or the corresponding stage entry in the idea index for several tests. Link the underlying reports and preserve previous conclusions.
