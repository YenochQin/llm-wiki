---
name: exp
description: Design a test for an existing research idea, analyze returned experimental or calculation data against its design, or synthesize findings across tests for a stage decision.
---

# Design and assess research experiments

Start with the referenced idea, stage, indexed report, or target claim. For an idea, resolve its page and index as described in the [implementation workflow](../../docs/idea-data-archive.md#start-or-resume-implementation). When the user limits the assessment to supplied data, use the supplied design and values, identify their provenance and qualify any judgment that needs the index or original outputs. For a formal claim-linked experiment, use the [experiment page contract](../../docs/runtime-page-templates.en.md#experiment-rootexperiment-slugmd) and its existing evidence links. If the user is still choosing a research objective, use [ideate](../ideate/SKILL.md).

Follow the branch the user asks for. Give discussion, analysis and alignment judgments in the conversation. When asked to record work, use the existing report or index and apply the [archive and link rules](../../docs/idea-data-archive.md#record-a-test-before-and-after-execution). The user runs the experiment externally.

## Design a test

1. State the question this test must answer and the decision that depends on it. Tie both to the dated objective and current milestone, or to the target claim. Check the prior reports for a comparison that already answers it.
2. Specify the objects, baseline, varied factor, fixed conditions and observable. Define how the supplied outputs will yield the comparison, including units, reference, and the precision needed to distinguish outcomes. Record a numerical cutoff only when agreed or sourced. Identify confounding differences and the inputs and outputs needed to check them.
3. State the prediction before inspecting results. Say what would support it, contradict it, or leave the question open, and what each outcome changes. Apply [idea-check](../idea-check/SKILL.md) for an idea-linked test. For a new idea-stage report use the [test report template](../../docs/templates/idea-test-report.md). For a new formal experiment use the [claim-linked template](../../docs/templates/experiment-template.md). Both use the [experiment slug convention](../../docs/idea-data-archive.md#experiment-document-slugs).

## Analyze returned data

1. Read the original design and identify the actual inputs, outputs, batch and conditions. Describe what ran and any deviations. For historical data without a recoverable prediction, date the analysis and label the question exploratory.
2. Match objects, units, references and controls before computing differences. State the sign convention, uncertainty or available bound, and evidence locator for each comparison. Retain exceptions and identify which comparisons missing or incompatible inputs prevent. Distinguish inspected observations from historical report values.
3. Assess each prediction under its recorded criteria. Explain what the evidence establishes, competing explanations, and what remains unresolved. For an idea-linked test, apply the goal check to the result. For a requested save, append the dated analysis and decision to the original report or formal page and update any affected prediction rows. A repeat under the same design adds a batch. Preserve the original design and earlier assessments.

## Synthesize tests

Identify the reports, batches, objective revision and milestone covered. Group comparable findings by prediction and condition. Trace each conclusion to its reports, identify reused batches, and account for contradictory, negative and inconclusive outcomes. Explain any limit on combining values across methods or conditions.

Conclude with the evidence for meeting or missing the milestone, what remains unknown, and the decision to continue, redesign, defer or stop. Name a discriminating next test only when an open decision needs one. When recording a summary, append the dated conclusion to the test report for one test or the corresponding stage entry in the idea index for several tests. Link the underlying reports and preserve previous conclusions.
