# Verification

## Check the configuration and its consumers

- Parse before and after with a TOML parser, inspect the diff, and verify that the change implements the intended $J^\pi$ and occupation channels across all relevant entries. Check electron count, core consistency, both `2J` endpoints, reference coverage, and recipient leakage. Record the first affected layer. Where feasible, verify expected allowed and excluded occupations in a small basis with native rCSFs.
- For layer-by-layer runs, confirm the `csfs-split` source is the intended complete pool and check that its coverage includes all required configurations. Read the split targets in execution order. Require nested per-$l$ maxima and trace the largest consumed layer, including whether the workflow uses raw rows or the reordered split output. If splitting the terminal layer would reuse the pool's filename, give the pool a separate output and verify the resolved paths. Check that the terminal label and prefix ordering match what MCDHF consumes. Compare descriptor/header bindings and the LBL prefix manifest when available. Apply a matching check at the MCDHF/RCI handoff for existing orbitals.
- If the user is investigating a mismatch, report atom/charge, parity, and physical $J$ for each differing block. Compare actual sets of CSF identities in a common orbital representation when files are available. Separately check order where the solver or layer reuse relies on it. Equal counts can coexist with different CSFs.

## Estimate with the actual native version

When practical, make disposable generation-only copies for baseline and candidate and run the same supported `rcsfs` version, flags, resource settings, and comparable filesystem. Retain the physical fields unchanged in the copies and keep log and artifact paths in the scratch work directory. Native 4.3.1 writes a run log in the current directory even in estimate mode. The scratch filesystem's free-space result applies to that filesystem, so check the real destination separately when it differs.

For a single generation table, including one containing multiple lists, run from the scratch work directory as follows.

```fish
rcsfs csfsgenerate --config candidate-probe.toml --estimate-only --json
```

For a `[[csfsgenerate]]` batch, copy one entry at a time to a single `[csfsgenerate]` probe, retaining its own nested `[[csfsgenerate.lists]]` if present. This estimates the selected generation job without executing other tables in the workflow. Preserve union semantics by estimating all lists together for the main comparison. Treat list-by-list estimates as diagnostic counts with possible overlap. `--estimate-only` in 4.3.1 requires disk mode. If the production model uses memory mode, label a disk-mode probe accordingly and limit resource conclusions to the tested mode. For older versions, check help for the supported options. If the executable is unavailable or the estimate is too expensive, report the static checks and outstanding count/resource questions.

Record the native version, `pre_deduplication_records`, any relevant `space_checks`, and the memory budget used. Compare per-block actual unique counts only when generated evidence supports them. For a block-specific estimate, use a controlled probe with `j_min = j_max = 2J` and the desired reference parity, and label its counting stage. A completed estimate validates the native counting path under its inputs. Basis identity, production solver resources, and observable convergence require their own evidence.
