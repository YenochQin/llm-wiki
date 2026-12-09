---
name: rcsfs-config-optimize
description: Review or edit an existing rCSFs rcsfs.toml for atomic MCDHF or RCI when the user asks to add or restrict electron correlation, change the maximum CSF generation active space, or tune CSF size while preserving target correlation and symmetry. Covers multireference substitutions, core holes, parity-specific limits, and layer-by-layer splits.
---

# Optimize an rCSFs configuration

## Establish the baseline

- Use the file or TOML supplied in the conversation. If the path is implicit, identify the configuration the job actually reads from its runner, job configuration, or archived log. Resolve the atom and charge, electron count, target configurations and $J^\pi$ blocks, observable, intended MCDHF or RCI stage, and any pairing or resource constraints. Ask only for missing information that changes the choice or makes the target file ambiguous.
- Trace the selected configuration against the `rcsfs` version used by that job. Inspect [rCSFs configuration semantics](references/rcsfs-toml.md) and the cited source files. Inventory each generation entry and list, including its reference and closed core, substitution rank, donor and recipient shells, allowed holes, `2J` range, orbital limits, and consumed outputs. Use paired parity or isotope inputs when the request depends on comparing them.

## Design the smallest justified change

- Translate each requested effect into an occupation channel before editing. Use [Correlation and active-space choices](references/model-design.md) for VV, CV, CC, restricted higher substitutions, single substitutions, and selection of orbital limits. For every modified branch, name an intended allowed occupation change and an unintended change the selectors must exclude. Check both against electron conservation, parity, and reachable target $J$.
- Choose per-$l$ maximum $n$ for each affected parity and branch. Explain the limits using the existing model, the actual compatible orbitals when reusing a wavefunction, relevant atomic evidence, and the resource limit when known. Identify the first layer affected when generation or split settings change. When evidence supports only a candidate ceiling, give a baseline and a controlled comparison that could justify that candidate.
- Preserve user-selected physics and output contracts outside the requested change. Give advice or a focused diff when the user asks to discuss first. If asked to edit a named file, apply the scoped patch and preserve its comments and structure. Put experimental alternatives in separate files when requested or when the original is needed for reproducibility. Keep generated and historical calculation outputs separate from input edits.

## Verify and report

- Use [Verification](references/verification.md) to check the TOML, branch intent, split sequence, actual orbital coverage, and relevant output paths. Use isolated native estimates when in scope and affordable. Keep full CSF generation, GRASP runs, and job submission subject to their own authorization.
- Return the edited path or copy-ready patch, exact old and proposed limits, and branch changes with intended and excluded correlation channels. Report the affected parity and $J$ blocks, resource or CSF comparisons available, the evidence behind the ceiling, and any unverified basis or observable. Distinguish structural coverage, feasibility, and physical convergence.
