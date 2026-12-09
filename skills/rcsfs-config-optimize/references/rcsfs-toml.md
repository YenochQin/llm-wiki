# rCSFs configuration semantics

These details were checked against rCSFs 4.3.1 source. Use the actual job version for the final decision, especially for generation modes, output naming, and splitting. Check the installed executable with `rcsfs --version` and `rcsfs csfsgenerate --help`. Locate the `rCSFs` checkout from the active workspace or the package's source and consult these paths relative to its root.

| Question | Source |
| --- | --- |
| TOML models, accepted keys and options | `src/cli/generation.rs`, `src/cli/arguments.rs`, `src/cli/templates.rs`, `examples/two_generation_lists.toml` |
| Input lists, batch order, `conf`, `as`, output and split source resolution | `src/cli/config.rs`, `README.md` |
| Core normalization, donor and recipient selection, occupation bounds | `src/configuration_generation/shared_generation/electron_occupation_enumeration.rs` |
| Angular coupling and populated $J^\pi$ blocks | `src/configuration_generation/shared_generation/angular_coupling_generator.rs`, `docs/CSF_GENERATION.md` |
| Split selection, nesting and row order | `src/descriptor_operations/lbl_split.rs`, `docs/CSF_DESCRIPTOR_GUIDE.md` |

## Tables and naming

- A single `[csfsgenerate]` is one generation job. A flat model holds `inactive_core`, `reference_configuration`, `active_space`, `j_min`, `j_max`, and `excitations`. The default `orbital_order` is `"*"`.
- `[[csfsgenerate.lists]]` combines two or more branches into one descriptor/header pair. Each list supplies its own `reference_configuration`, `active_space`, `j_min`, `j_max`, and `excitations`. Put `inactive_core` and optional `orbital_order` on the parent generation job. Keep the same electron count and closed core across branches. References contribute according to their individual parity. The combined output de-duplicates complete CSF rows.
- `[[csfsgenerate]]` defines separate generation jobs in the top-level batch. Each can be flat or contain its own lists. `as` and top-level `conf` participate in output naming. They have no effect on the orbital limits. Check explicit `output` overrides and the descriptor/header paths actually consumed. With `conf`, a split can infer its input from the last generation entry when paths are omitted.

## Reference selectors

`reference_configuration` is an array of strings such as `"1s(2,c)2s(2,i)2p(6,5)3s(2,*)"`. Shell labels are nonrelativistic $nl$ and occupations are summed over the relativistic partners.

| Selector | Effect in this version |
| --- | --- |
| `c` | Full, fixed shell included in the closed core. Maintain consistent closed-core membership. |
| `i` | Fixed at the specified reference occupation. `{orbital}(0,i)` fixes an empty recipient. |
| `*` | Active shell, subject to the substitution budget and occupation constraints. |
| Integer $m$ | Active shell with effective minimum $\min(m,q_{\mathrm{ref}})$. A full `np(6,5)` permits at most one hole in that shell. |
| `d` | Empty reference shell with even final occupation, subject to the budget. |

`excitations` sets the maximum number of electrons moved per reference. `0` holds the nonrelativistic occupations and still generates allowed relativistic couplings. For `excitations = -k`, the parser uses budget $k$ and supplies `d` for absent in-range non-core shells. An explicit selector wins for a shell already present. Read both the sign and the selectors when auditing pair transfers.

`inactive_core` selects the predefined core (`0` none, `1` He, `2` Ne, `3` Ar, `4` Kr, `5` Xe, `6` Rn). Resolve the actual shells from source and parsed input. The transcript normalizer handles `5` and `6` through a smaller predefined core plus inserted closed shells with legacy orbital-walk behavior. To open a predefined core shell, choose a smaller predefined core and represent the newly explicit shells with the required occupations and selectors. Recount electrons and confirm the intended closed core across lists. A closed shell and a fixed peel shell play different roles in the generated basis and header.

## Active space and symmetry

- `active_space = "7s,6p,5d,4f"` supplies one maximum $n$ per $l$ and ends with the highest listed $l$. An omitted, non-core shell inside its symmetry's bound defaults to empty and active for nonnegative excitation rank. Explicit reference entries in the parser's orbital slot range retain their selectors, so also check explicit shells outside the individual maxima. To exclude an individual orbital from the cumulative range, constrain it in every reference where the exclusion applies.
- Check that each reference shell fits the parser's orbital range. For 4.3.1 the nominal generation limits are $1 \le n \le 30$ and $0 \le l < n$ with $l \le 10$. Occupation and angular-coupling support can impose tighter limits. Check the implementation and native estimate for high-$l$ or highly occupied cases.
- The occupation walk conserves electron count and $\pi=(-1)^{\sum_l lq_l}$ for each reference. `j_min` and `j_max` are inclusive physical `2J`, advance in steps of two, and each endpoint must have the same integer parity as the electron count. Distinguish these values from `2J+1` in V3 rows. Inspect target blocks for actual support from the specified occupations and coupling.
