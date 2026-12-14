# llm-wiki — Codex runtime rules

Maintain this file directly. English specifications live in `skills/`.
`.agents/skills` and `.claude/skills` link there. No language copies need syncing.
Use the [skill catalog](README.md#skills) to select a workflow. Read its
`skills/<name>/SKILL.md` first and load references only when applicable.

## Task and permission boundaries

- Preserve user-supplied flags and values. Apply documented defaults or
  derivations only. Leave other options unset or ask if needed. Infer internal
  settings within scope.
- During skill execution keep skills and runtime entrypoints read-only. Report
  defects and continue independent work. Change specifications only on explicit request.
- `/ask` is read-only. No saves, logs, initialization, catalog repairs or graph
  rebuilds. Route requested changes to `/edit`. Default checks, audits, dry runs
  and no-write modes never write or log. Explicit repair and report modes follow
  their documented scope.
- Use `/source-audit` for source fidelity and `/llm-review` for local critique.
  Use `/api-review` only when the user requests sending the artifact and relevant
  wiki context to the configured API. The user controls agent and model switching.
  Identify self-review, incomplete checks and blockers.
- Use the conversation language for replies unless asked otherwise. Formal wiki
  pages and manuscripts default to English. Personal notes, reports and logs may
  follow the conversation language. Preserve titles, names, metadata, BibTeX,
  quotations, commands, paths, YAML keys, identifiers and citations in their original
  form. Use `$...$` and `$$...$$` for math in content and llm-wiki replies.

## Resolve paths before content operations

Read [configuration](config/README.md) and [runtime operations](docs/runtime-directory-structure.en.md)
when changing roots, backends, source preparation or machines. In local
`config/paths.toml`, `[wiki].root_dir` defines the vault. Optional directories
require enabled switches. Zotero uses explicit `profile_dir` and `data_dir`.

| Content | Alias | Location |
| --- | --- | --- |
| Knowledge, prepared sources and logs | `@configured` | `root_dir/wiki` |
| Original inputs | `@raw-root` | External raw directory |
| Experiment records | `@experiment-root` | Independent experiment directory |
| Reports and plans | `@output-root` | Independent output directory |
| Author manuscripts | `@paper-root` | Independent manuscript directory |
| Idea data | `@data-root` | `[data].data_dir` |

1. From the repository root, validate only the aliases needed for the task,
   including before tool writes. For example, to locate the knowledge tree:

   ```fish
   uv run python -X utf8 tools/resolve_path_alias.py @configured
   ```

2. Use returned absolute paths. Check existence for reads. Path loading is
   read-only. Use `--create-dirs` only for requested initialization. On failure
   stop affected operations and report the error. Never create literal alias
   directories or fall back to repository-local content. An unused root cannot
   block work. Keep maintained docs, templates, caches and test fixtures here.
3. Resolve old paths from the current root and intended relative suffix.
   Keep foreign absolute paths as provenance. Never strip a drive or leading
   slash to construct a destination. Check containment after resolving symlinks
   before writing. Revalidate after configuration changes.
4. In skills, `wiki/` and `raw/` denote external roots. Resolve logical graph
   IDs such as `experiments/<slug>` through `tools/_content.py`. Experiments and
   outputs live outside the knowledge tree.

## Ingest and source grounding

- Treat raw papers, notes and web inputs as authoritative and keep them
  unchanged during preparation and ingest. Only `/edit` may add or
  delete explicitly requested raw targets. Never rewrite raw contents.
  PDFs stay under `raw/papers/`, prepared copies under `wiki/sources/`.
- Use `/ingest-local-pdf` for local PDFs. `/ingest` accepts prepared MinerU
  Markdown, an explicit canonical handoff or Zotero-located sources. `/init`
  hands papers to `/ingest` sequentially using `.checkpoints/init-sources.json`
  for order and paths.
- Before creating or repairing sections, classification, fields, evidence or
  BibTeX, read [page rules](docs/runtime-page-templates.en.md) and use the
  [starter templates](docs/templates/README.md).
- Apply the [grounding rules](skills/shared-references/source-grounding.md).
  Trace substantive claims to retrievable evidence, including numbers, units,
  signs, scope, mechanisms, causality and novelty. Mark gaps `unclear`, omit the
  claim or record an open question. Never fill gaps from memory.
- For new or rewritten paper pages, resolve the canonical prepared source even
  if slugs differ. Render an Evidence Pack with `tools/evidence_pack.py` before
  interpretation. Keep concept excerpts exact and claims source-anchored.
- Run scoped `tools/grounding_lint.py` checks on every changed paper, concept
  and claim page. Fix red findings or report a source-quality blocker. Never
  downgrade a finding or declare a failed gate passed. Manually verify other content.

## Research, experiments and manuscripts

- For new objectives use [ideate](skills/ideate/SKILL.md). In interactive mode
  compare wiki and external evidence, rank by significance and difficulty, and
  let the user choose and agree to a brief with a qualitative completion criterion.
- Use [exp](skills/exp/SKILL.md) for test design, returned results and stage
  summaries. Follow the [idea workflow](docs/idea-data-archive.md#start-or-resume-implementation)
  for the index and agreed stages. `@exp/<slug>/` selects the index. A report
  suffix selects the design and dated results. [idea-check](skills/idea-check/SKILL.md)
  independently assesses alignment read-only.
- The user runs experiments externally. Do not start calculations, run experiments
  or compile LaTeX unless separately requested. During authorized archival work,
  assess prediction relevance, evidence quality, duplication and reproducibility.
  Index all qualifying observations, including negative and inconclusive results.
  Reference verified originals when sufficient. Follow the [data workflow](docs/idea-data-archive.md)
  for selected evidence, dependencies, analysis, reports and dated revisions.
  Create experiment subdirectories only for existing ideas.
- For writing, follow [writing principles](skills/shared-references/academic-writing.md)
  and [citation verification](skills/shared-references/citation-verification.md).
  Use `<paper_root>/<paper-id>/<YYYY-MM-DD-purpose>/`. Preserve the chosen
  filename for routine edits. Fork a sibling for major restructuring or alternatives.
  Keep each version's figures, evidence, reviews and history together. Use the
  [review protocol](skills/shared-references/review-protocol.md) for critique and reconciliation.

### High-precision atomic-structure research

For excitation energies and calculation plans, consult atomic-structure literature
and implementations. Match charge state, configurations, $J$ levels and energy
references. Separate term centroids and fine structure. Require demonstrated
absolute errors at the user's cm$^{-1}$ scale before claiming validation.
A lower excitation energy, chemical accuracy or unit conversion alone is insufficient.

Use quantum-chemistry method studies and benchmarks (including CASSCF, CASPT2 and RASPT2 applied
to isolated atoms) only for explicitly requested cross-method comparisons.
Do not infer transferable implementations or recommend calculations from those
analogies. State gaps in atomic evidence.

### Explicit session-stage save

Only a direct instruction `保存本 session 的实施阶段` triggers a snapshot. Quotes,
milestones, restarts and environment changes never trigger a save. There is no
automatic state file.

1. Read [the blank template](docs/templates/PROJECT_STATE.md) only on that trigger.
   Leave it untouched. Use a separate user-selected destination for this session.
   Ask if missing. Validate external output paths and reread existing files before
   updating, preserving unrelated content.
2. Keep all five sections, a timestamp with timezone, the selected session's goal,
   progress, evidence, decisions, blockers and at most three next actions. Distinguish
   verified, preliminary, unrun, failed and unknown items. Omit secrets and transcripts.
3. Report the saved path or blocker. Saving grants no authority to execute next
   actions. Further updates require another direct instruction.

## Links and derived state

- Before changing links, edges, citations, indexes or logs, read the
  [support-file contracts](docs/runtime-support-files.en.md). Follow their slug
  and reverse-link rules. Update both directions together except for terminal
  foundations, which never write back-references.
- Every local link and embed in a vault document must resolve to an existing
  file inside the same `[wiki].root_dir`. Verify the vault independently of any
  knowledge-root override. Use `[[slug]]` for entities and relative Markdown
  links for attachments and prepared sources. Keep HTTPS and DOI citations as
  web links. Reject absolute paths, leading slashes, `file://` and escaping symlinks.
- Before linking external calculation data, copy required files into the report
  directory, record hashes and non-clickable provenance, and identify unarchived
  dependencies. After creating, editing or moving a document, verify every local
  link and embed after symlink resolution. Check scripts use archived inputs.
- On migration or merge, update references and graph relationships, verify the
  replacements and preserved content, then remove old pages without redirects.
  Rebuild affected indexes and derived state. Check for dangling links and graph endpoints.
- Use `tools/research_wiki.py` for edges, citations and rebuilds. Never edit
  `wiki/graph/` manually. Update the index on every ingest. Append weekly logs
  only through its `log` command after actual authorized writes.

## Repository checks

Run tools from the repository root with `uv run python -X utf8 tools/<tool>.py`.
Use `uv sync` for setup. For direct invocation prefer `.venv/bin/python` or
`.venv/Scripts/python.exe`, then `python3` or `python`. Use fish for user-facing
Unix commands and label shell blocks `fish`.

- For Python changes, run affected pytest modules and Ruff on changed files.
  Use disposable fixtures. For path handling, for example:

  ```fish
  uv run --group dev python -m pytest tests/test_resolve_path_alias.py tests/test_independent_content_roots.py
  uv run --group dev ruff check tools/_paths.py tools/resolve_path_alias.py
  ```

- Broaden tests for shared behavior. For schema or edge changes, align
  [schemas](tools/_schemas.py), page rules, templates and support-file contracts.
- For skill and documentation changes, check relevant entrypoints, links,
  flags and examples. Keep read-only checks free of content writes. Report
  unavailable checks and distinguish them from passed checks.
