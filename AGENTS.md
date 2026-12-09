# llm-wiki — Runtime Rules

> Personal research wiki; Codex runtime entrypoint. Maintain this file directly.
> English skill specifications live in `skills/`; `.agents/skills` and `.claude/skills` link there. There are no language copies to synchronize.

## Storage and source ownership

- Machine-local paths use `config/paths.toml`: `[wiki].root_dir` is the vault; knowledge uses `root_dir/wiki`. Other `[wiki]` keys are booleans enabling same-named directories (`experiment`, `paper_draft`, `raw`, `output`, or custom keys such as `beamer`). False/omitted keys are disabled. `[zotero]` contains explicit `profile_dir` and `data_dir`; no OS/profile selection. Loading is read-only; `resolve_path_alias.py --create-dirs` explicitly initializes enabled directories.
- Resolve only the external roots needed by the task: `wiki_root` for knowledge/logs, `experiment_root` for experiment records, `output_root` for reports/plans, `raw_root` for original inputs, `paper_root` for author manuscripts, and `[data].data_dir` (`@data-root`) for idea data. A missing required root is an error; an unused root does not block work. Never fall back to repository-local content directories. Maintained docs/templates and disposable tool caches/test fixtures remain repository assets.
- `wiki/` and `raw/` in skills denote those external roots. Experiments and outputs use `@experiment-root` and `@output-root`; they are independent roots alongside wiki, not wiki subdirectories. Graph node ids such as `experiments/<slug>` remain stable logical identities; resolve them through the content-path helpers. Before content file operations (including tool writes), validate the needed aliases with `uv run python -X utf8 tools/resolve_path_alias.py ...`; it rejects missing or in-repository content roots. Use returned absolute paths for direct file operations; never create literal alias directories. Revalidate if configuration changes.
- Cross-machine paths: resolve destinations from the current machine's configured root and the intended root-relative suffix. Treat absolute paths from another machine, old conversations, and existing documents as provenance, not write destinations; never strip a leading slash or drive prefix to reuse them as relative paths. Before writing, verify the absolute destination remains inside the intended resolved root. If alias resolution fails, stop the affected content operations and report the error; do not guess a replacement path.
- Raw papers, notes, and web inputs are authoritative and read-only during preparation/ingest. `/edit` may add/delete explicitly requested raw targets, but must not rewrite existing raw contents. Prepared/copy sources belong under external `wiki/sources/`; PDFs stay under `raw/papers/`.
- Manuscripts use `<paper_root>/<paper-id>/<YYYY-MM-DD-purpose>/`: stable undated topics with independent dated versions. Routine edits retain the selected draft/source filename; major restructuring or separate alternatives fork a sibling, preserving the parent. Keep figures, evidence, reviews, and history in that version.

## Skill execution and permissions

- Read the selected `skills/<name>/SKILL.md` first, then its references only when their stated condition applies. Use the catalog below when choosing a skill; do not preload every skill or manual.
- Treat skills and runtime entrypoints as read-only while executing a skill. Report defects and continue within safely executable scope; edit specifications only when the user explicitly requests skill/runtime changes.
- User-facing flags and values are user-owned. Never invent, flip, or drop them based on repository state. Use omission defaults/derivations only when the skill documents them; otherwise leave unset or ask. Internal settings may be inferred within scope.
- `/ask` is strictly read-only: no saved answers, logs, initialization, catalog repairs, or graph rebuilds. Requested saves/changes belong to `/edit`. Default checks/audits and dry-run/no-write modes do not write or log; explicit repair/report modes follow their documented scope.
- Use `/source-audit` for source fidelity and `/llm-review` for artifact critique in the current agent. Use `/api-review` when the user requests sending an artifact and relevant wiki context to the configured model API. The user controls agent/model switching. Label self-review honestly and keep incomplete checks/blockers visible.
- Calculations/experiments are planned and assessed through conversation; the user executes them externally. When reading new results or reviewing historical files for an idea, first assess relevance to a prediction, evidentiary value, duplication and reproducibility. Index qualifying observations, including negative and inconclusive results. Reference verified originals where sufficient and archive only the selected evidence and dependencies. Follow [the idea data workflow](docs/idea-data-archive.md) for storage, analysis, reporting and dated revisions. Create experiment subdirectories only for existing ideas. Explicit read-only modes stay read-only. Do not execute new calculations/experiments or compile LaTeX unless separately requested.

- Develop new research objectives with [ideate](skills/ideate/SKILL.md). In interactive mode, compare wiki and external evidence, rank objectives by significance and difficulty, then let the user choose and agree to a project brief with a qualitative completion criterion.
- When implementation begins, follow the [idea workflow](docs/idea-data-archive.md#start-or-resume-implementation) to create the same-slug experiment index and agreed stage directories. In conversation, resolve `@exp/<slug>/` locally and start from its index; a report suffix selects the design and dated results directly. Apply [idea-check](skills/idea-check/SKILL.md) before committing to a test and after assessing its results. A standalone alignment question is read-only.

## Explicit session-stage save

- `docs/templates/PROJECT_STATE.md` is a reusable blank template. Keep its placeholders intact; repository changes and session progress are not recorded in it. There is no automatically maintained project state file.
- Trigger: only when the user directly instructs `保存本 session 的实施阶段`, read the template and save a snapshot of the current session's implementation stage. Quoting or discussing this phrase does not trigger a save. Task completion, milestones, session starts/resumptions, and environment switches do not trigger reading or maintaining a state document.
- Destination: use the separate output file explicitly selected by the user for this session; if none is selected, ask for the destination before writing. Apply the external-root and alias-validation rules above to research outputs. Never use the template as the destination or create a repository state file by default. Reread an existing destination before updating it and preserve unrelated content.
- Scope: retain the template's five sections and summarize only the selected session's objective, actual implementation progress, evidence, decisions, blockers, and at most three next actions. Record a timestamp with timezone; distinguish verified, preliminary, not run, and failed results. Mark unknown or unchecked information explicitly; omit secrets and chat transcripts. Saving does not authorize executing next actions, and further updates require another explicit trigger. Report the saved path or the actual blocker; never claim an unsuccessful save succeeded.

## Language and formatting

- Respond in the user's conversation language unless asked otherwise. Formal wiki pages and manuscripts default to English unless the user requests another language; personal notes, run reports, and logs may follow the conversation language.
- Preserve source-language titles, names, original metadata, BibTeX, and exact excerpts. Keep commands, paths, YAML keys, identifiers, and citations unchanged; bilingual terminology may clarify source-specific terms.
- Use `$...$` for inline math and `$$...$$` for display math in generated content and conversational llm-wiki output.

## Source grounding

- Before drafting/repairing page structure, fields, or sections, read `docs/runtime-page-templates.en.md`; it owns classification rules, Evidence Pack syntax, BibTeX placement, concept excerpts, and claim provenance. Use `docs/templates/` for starter files.
- Every substantive statement must trace to retrievable evidence. Numbers, units, signs, causal/mechanistic wording, novelty/superlatives, and scope claims require direct support. If evidence is insufficient, write `unclear`, omit the assertion, or record an open question; never fill gaps from model memory.
- Generated/rewritten paper pages require an Evidence Pack before interpretation, extracted from canonical prepared sources and rendered with `tools/evidence_pack.py`. Keep concept excerpts exact and claim evidence source-anchored. Page and source slugs may differ; resolve actual provenance rather than guessing by filename.
- `/ingest` consumes prepared MinerU markdown, an explicit canonical handoff path, or Zotero-located sources; raw local PDFs use `/ingest-local-pdf`. `/init` prepares sources and hands papers to `/ingest` sequentially using `.checkpoints/init-sources.json` as the order/path authority.
- Run the scoped `tools/grounding_lint.py` gate on every touched paper/concept/claim page. Fix red issues or report a source-quality blocker; never downgrade them or claim a passed gate. Manually ground other generated content; see the shared discipline below.

## High-precision atomic-structure research

- For atomic excitation energies and calculation plans, retrieve evidence from atomic-structure literature and implementations, with accuracy assessed against the user's cm$^{-1}$-scale requirements. Compare the relevant charge state, configurations, and $J$-resolved levels using consistent energy references; distinguish term centroids from individual fine-structure levels.
- Exclude quantum-chemistry method studies and benchmarks (for example, CASSCF/CASPT2/RASPT2 studies), including their applications to isolated atoms, as the basis for recommending these atomic calculations. Shared physical concepts do not establish equivalent accuracy or a transferable implementation. Use such sources only when the user explicitly requests a cross-method comparison.
- Require demonstrated absolute errors at the relevant accuracy scale before presenting a method as a validated solution. Converting eV or kcal/mol errors to cm$^{-1}$, meeting chemical-accuracy criteria, or observing a decrease in a calculated excitation energy does not establish the required atomic accuracy. When suitable atomic evidence is missing, state the gap rather than proposing further calculations from quantum-chemistry analogies.

## Links and derived state

- **Mandatory — vault-contained file links.** Every local file link or embed in a document saved in the Obsidian vault MUST resolve to an existing file inside that same vault. The vault is `[wiki].root_dir` in this machine’s `config/paths.toml`, not its `wiki/` child. Resolve and verify that boundary; never reuse another machine’s path or infer it from an overridden knowledge root.
- Use resolving wikilinks for entities and document-relative Markdown paths for local attachments. Persisted documents MUST NOT use OS-absolute paths, leading-slash file targets, `file://` URLs, or links/symlinks escaping the vault. Before linking external calculation data, copy the necessary files into the report's own directory, preserve source paths as non-clickable provenance and record hashes, then link the copies. Report any unarchived dependencies explicitly; never present an external dependency as a self-contained attachment. Normal HTTPS/DOI literature citations remain web citations, not local file links.
- **Completion gate:** resolve every local link/embed in each changed document, verify existence and containment after resolving symlinks, and check that accompanying scripts read the archived inputs instead of hard-coded external or former report paths. Apply this check after moving a report as well as after creating or editing one.
- Entity links use resolving `[[slug]]` wikilinks; prepared-source/external citations use ordinary Markdown links. Paper filenames use Zotero/Better BibTeX `citationKey`, or `author_year_veryshorttitle` without one; other page slugs are lowercase and hyphen-separated.
- Maintain reverse links simultaneously with forward links. Foundations are terminal: they receive links and never write back-references. Read the cross-reference matrix below before changing relationships.
- When migrating or merging documents, update all references and graph relationships to the final canonical documents. Verify that the final documents exist and preserve the intended content, then delete the old pages; do not retain redirect stubs. Rebuild affected indexes and derived state, and verify that no active links or graph endpoints still target the deleted pages.
- `wiki/graph/` is tool-owned derived state: use `tools/research_wiki.py` for edges, citations, and rebuilds; never edit it manually. Read the graph contract below before adding edges/citations.
- Update the index on every ingest. Append weekly logs only through `tools/research_wiki.py log` after actual authorized writes; read-only/default/dry-run operations do not log.

## Python execution

- Prefer the project interpreter (`.venv/bin/python` on Unix/macOS or `.venv/Scripts/python.exe` on Windows) when using direct invocation; otherwise use `python3`/`python`. Skills normally use the uv command below.
- Run tools from the repository root as `uv run python -X utf8 tools/<tool>.py ...`; setup creates/updates the project environment with `uv sync`. Environment loading, aliases, backends, and integration details are in the directory/configuration references below.

## Read on demand

| When needed | Maintained reference |
|-------------|----------------------|
| Select a skill or inspect its invocation | [Skill catalog](README.md#skills), then that skill's `SKILL.md` |
| Create/repair page fields, body sections, classification, evidence cards, or BibTeX | [Page templates](docs/runtime-page-templates.en.md); [starter templates](docs/templates/README.md) |
| Change links, graph edges/citations, the index, or weekly logs | [Links and support-file contracts](docs/runtime-support-files.en.md) |
| Resolve external roots, source preparation, environment/backend behavior, or repository migration | [Directory and runtime operations](docs/runtime-directory-structure.en.md); [configuration](config/README.md) |
| Generate or verify evidence-backed content | [Source grounding discipline](skills/shared-references/source-grounding.md) |
| Review an artifact or reconcile review findings | [Review protocol](skills/shared-references/review-protocol.md) |
| Write academic prose or verify bibliography | [Writing principles](skills/shared-references/academic-writing.md); [citation verification](skills/shared-references/citation-verification.md) |
| Change entity schemas/edge enums or their human-readable contracts | Keep [tools/_schemas.py](tools/_schemas.py), page templates/starter templates, and support-file contracts consistent |
