# Correlation and active-space choices

## Map correlation to substitutions

Decide which nonrelativistic occupations must appear and which must be excluded. For each reference, specify the allowed donor shells, maximum holes per shell and across any shell group, permitted recipients, and substitutions that can occur together. Overlapping list results form a union. Check restrictions on every branch that could independently generate the same unwanted occupation. If the user needs finer restrictions than the reference selectors encode, spell out the required configuration families or identify the need for a separately supported selection step.

| Requested contribution | Configuration design and check |
| --- | --- |
| Static or near-degeneracy correlation | Use the target states and observed configuration mixing to justify MR membership. Check each reference's parity and whether the targets can couple to it. Keep an existing unexcited MR entry at `excitations = 0` distinct from the larger correlation expansion. |
| Valence–valence (VV) | Allow substitutions from the specified valence shells with core occupations fixed. Match the requested rank and verify that parity and recipient limits allow the relevant valence pairs. |
| Core–valence (CV) | For a one-core-hole expansion, give a full core shell of occupation $q$ a minimum $q-1$. Include valence donors for mixed double substitutions. If the cap is one hole **across a group**, open one core donor per reference branch and fix the others. Setting several minima in a single reference permits simultaneous holes within the rank budget. A typical combined VV+CV SD branch can also contain core singles. |
| Core–core (CC) | Permit two core holes in the requested same-shell or cross-shell channels. Encode these explicitly with the corresponding minima and rank. Fix valence occupations for a core-only expansion when intended. An upper bound of two holes admits lower-hole cases, so check or select exact occupations if exclusivity matters. |
| Restricted triples or higher substitutions | Specify which substitutions may occur together with each core-hole pattern. `excitations = 3` permits up to three moved electrons from each reference. Selectors can exclude a two-hole channel even with that rank. For a short list of exact target occupations, consider separate `excitations = 0` references and check their $J^\pi$ coverage. |
| Selected core singles or orbital-polarization channels | Open the named donor up to one hole, set `excitations = 1`, and fix spectator occupations, including empty forbidden recipients. Enumerate reachable destinations using parity first and $J$ coupling second. A single substitution that preserves parity can change $l$ by an even integer. |

Occupations classify the space offered to the solver. The importance of a channel for an observable depends on its mixing and matrix elements. Use the GRASP manual and theory paper for the active-set construction and physical terminology. [GRASP Manual for Users, §4.3](https://doi.org/10.3390/atoms11040068) · [An Introduction to Relativistic Theory as Implemented in GRASP, §4](https://doi.org/10.3390/atoms11010007)

## Choose the generation ceiling

1. Write each branch's present cumulative maxima $n_{\max}(l)$ and the reference orbitals it requires. Distinguish these maxima, the orbitals introduced or varied at each MCDHF layer, and the radial orbitals available to the target calculation. For fixed-orbital RCI, use the actual orbital file as the feasibility limit, checking every occupied relativistic partner available to each parity. When new orbitals are intentional, identify which ones need to be supplied or optimized before use.
2. Use a converged or feasible baseline from the same atom, charge, $J^\pi$ states, observable, and stage where available. For published limits, record the source table, included correlation, which orbitals were varied, and what observable was compared. Label any extrapolation to another parity, species, or property as a proposed setting. For excitation-energy targets, require atomic benchmarks with matched level references and relevant absolute errors in cm$^{-1}$ before claiming accuracy.
3. Choose candidate ceilings by varying $n$ at fixed $l_{\max}$ and adding a higher $l$ symmetry as separate comparisons when practical. Keep MR, hole rules, symmetry blocks, and the appropriate orbital/optimization policy matched so that the effect of a ceiling change can be assessed. Test added core or higher-rank channels separately when their effect needs attribution. Give explicit comma-separated limits for each parity and branch, with the reason for any lower branch-specific cutoff.
4. For paired parities or isotopes, check relative balance with matched states and comparable correlation coverage. Different MR orbitals can require different numerical ceilings. Report the reason and check the requested energy differences or matrix elements across the paired models. If the goal is to isolate an isotope effect, verify matching CSF construction and basis identities first.
5. Fit the candidate to the actual orbital availability and generation/solver budget. Estimate the cost by branch or symmetry where necessary, and retain requested channels when considering a smaller space. A largest feasible candidate and the smallest ceiling meeting a specified observable tolerance answer different questions. Use available observable changes over successive layers or controlled comparisons to justify the scientific stopping point. If those data are missing, describe the proposed ceiling and the next informative comparison without asserting convergence.

## Example of a recipient restriction

This small Be I fixture illustrates a $1s$ single-substitution channel with frozen $2s^2$ spectators. It allows an electron to move to $3s$ and excludes $3d$ even though the active-space bounds include it. Removing `3d(0,i)` admits a $1s\,2s^2\,3d$ configuration that reaches even $J=2$. Narrowing the range to `j_min = j_max = 4` in a probe makes this behavior easy to check.

```toml
conf = "be_core_single"

[csfsgenerate]
inactive_core = 0
reference_configuration = ["1s(2,1)2s(2,i)3d(0,i)"]
active_space = "3s,3d"
j_min = 0
j_max = 4
excitations = 1
```
