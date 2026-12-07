#!/usr/bin/env python3
"""LLMWiki — Wiki Knowledge Engine.

Core operations for a wiki-centric research knowledge base: entity metadata
read/write, typed graph management, knowledge-state queries, purpose-driven
context compilation, lifecycle enforcement, and audit logging.

Called by skills via:  Bash: python3 tools/research_wiki.py <command> [args]

Commands:
    # Infrastructure
    init <wiki_root>
    slug "<title>"
    log <wiki_root> "<message>"

    # Frontmatter operations
    read-meta <path> [field]
    set-meta <path> <field> <value> [--append]

    # Graph operations
    add-edge <wiki_root> --from <id> --to <id> --type <type> --evidence "..." [--confidence high|medium|low]
    remove-edge <wiki_root> --from <id> --to <id> --type <type> --expected-evidence "..."
    set-edge-evidence <wiki_root> --from <id> --to <id> --type <type> --evidence-file <path>
    add-citation <wiki_root> --from papers/a --to papers/b [--source literature_api]
    batch-edges <wiki_root>                          # reads JSON array from stdin
    remap-graph-nodes <wiki_root> --mapping <json-file>
    dedup-edges <wiki_root>
    dedup-citations <wiki_root>
    prune-dangling-graph <wiki_root>                 # remove rows whose endpoints no longer exist

    # Knowledge queries
    find <wiki_root> <entity_type> [--field value ...]
    query <wiki_root> <subquery> [options]
    neighbors <wiki_root> <node_id> [--depth N] [--edge-type T] [--incoming|--outgoing]

    # Derived data
    compile-context <wiki_root> --for <purpose> [--max-chars 8000]
    rebuild-context-brief <wiki_root> [--max-chars 8000]   # alias for compile-context --for general
    rebuild-open-questions <wiki_root>
    rebuild-index <wiki_root>

    # Lifecycle
    transition <path> --to <status> [--reason "..."]

    # Statistics
    stats <wiki_root> [--json]
    maturity <wiki_root> [--json]

    # Checkpoint (batch operation resume)
    checkpoint-save <wiki_root> <task_id> <item> [--failed]
    checkpoint-load <wiki_root> <task_id>
    checkpoint-clear <wiki_root> <task_id>
    checkpoint-set-meta <wiki_root> <task_id> <key> <value>
    checkpoint-get-meta <wiki_root> <task_id> [<key>]

Purpose:
    Provide the stable command surface that skills use for wiki metadata,
    graph, log, context, checkpoint, and query operations.

Inputs:
    A wiki root path or @configured for commands that operate on the vault.

Writes:
    Depends on subcommand. Mutating commands write wiki pages, graph JSONL,
    derived context files, logs, or checkpoints. Query commands print JSON/text.

Safety:
    Do not pass the code repository root as wiki_root. Use @configured or an
    explicit wiki vault path. Graph files should be changed through these
    commands rather than manual edits.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from _page_scan import markdown_pages

import frontmatter
import yaml
from _cli_io import configure_utf8_stdio
from _paths import load_paths, resolve_runtime_path
from _content import (
    active_content_paths, configure_content_paths, content_directory,
    content_path, reference_slug,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
# Schema constants are re-exported from _schemas so this module and lint.py
# share a single source of truth — see tools/_schemas.py.
from _schemas import (  # noqa: E402
    CITATION_SOURCES,
    EDGE_CONFIDENCE_VALUES,
    ENTITY_DIRS,
    SYMMETRIC_EDGE_TYPES,
    VALID_EDGE_TYPES,
    edge_endpoint_matches,
    edge_expected_endpoint,
    edge_is_legacy_for_endpoint,
    edge_is_symmetric,
    edge_legacy_replacement_message,
    edge_requires_confidence,
)

DERIVED_DIR = "graph"
LOG_DIR = "log"
LOG_HEADER = "# log\n\n"


def _json_dumps(obj, **kwargs) -> str:
    """JSON dump helper that tolerates YAML date objects from frontmatter."""
    kwargs.setdefault("default", str)
    return json.dumps(obj, **kwargs)


STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "for",
        "in",
        "on",
        "with",
        "via",
        "and",
        "to",
        "by",
        "is",
        "are",
        "from",
        "that",
        "this",
        "its",
        "at",
        "as",
        "or",
        "be",
        "it",
        "not",
        "but",
        "we",
        "can",
        "do",
        "has",
        "have",
        "was",
        "were",
        "been",
        "our",
    }
)

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---", re.DOTALL)


def _looks_like_project_root(path: Path) -> bool:
    return (path / "pyproject.toml").exists() and (path / "tools").is_dir()


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _validate_cli_wiki_root(raw_wiki_root: str) -> str:
    """Reject ambiguous wiki roots that would write wiki files into the repo."""
    value = str(raw_wiki_root or "").strip()
    if not value:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": "wiki_root is empty; pass an explicit wiki root or @configured",
                }
            )
        )
        sys.exit(2)

    root = Path(value).expanduser()
    if not root.is_absolute():
        root = (Path.cwd() / root).resolve()
    else:
        root = root.resolve()

    project_root = load_paths().project_root.resolve()
    if root == project_root or _looks_like_project_root(root):
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": (
                        "Refusing to use the code repository root as wiki_root. "
                        "Pass @configured or the external wiki root explicitly."
                    ),
                    "wiki_root": str(root),
                    "project_root": str(project_root),
                },
                ensure_ascii=False,
            )
        )
        sys.exit(2)
    repo_wiki = project_root / "wiki"
    configured_wiki = load_paths().wiki_root.resolve()
    if configured_wiki != repo_wiki.resolve() and _is_relative_to(root, repo_wiki):
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": (
                        "Refusing to use the code repository's wiki/ directory as wiki_root "
                        "while config/paths.toml points at an external wiki root. "
                        "Pass @configured or the external wiki root explicitly."
                    ),
                    "wiki_root": str(root),
                    "configured_wiki_root": str(configured_wiki),
                    "project_root": str(project_root),
                },
                ensure_ascii=False,
            )
        )
        sys.exit(2)

    return str(root)


# ---------------------------------------------------------------------------
# Slug generation
# ---------------------------------------------------------------------------


def slugify(title: str) -> str:
    """Generate a kebab-case slug from a paper/concept title.

    Non-paper naming follows docs/runtime-support-files.en.md; this helper uses:
      - All lowercase, hyphen-separated, no spaces
      - Extract meaningful keywords from title, drop stop words
      - Keep first 5-6 keywords for reasonable length

    Examples:
        >>> slugify("LoRA: Low-Rank Adaptation of Large Language Models")
        'lora-low-rank-adaptation-large-language-models'
        >>> slugify("Attention Is All You Need")
        'attention-all-you-need'
    """
    # Normalize: lowercase, replace non-alphanum with spaces
    text = re.sub(r"[^a-z0-9\s]", " ", title.lower())
    words = text.split()
    # Filter stop words but keep short meaningful words (3+ chars or known terms)
    keywords = [w for w in words if w not in STOP_WORDS and len(w) > 1]
    if not keywords:
        keywords = [w for w in words if w]  # fallback: keep all
    if not keywords:
        return "untitled"
    # Cap at 6 keywords to keep slugs manageable
    return "-".join(keywords[:6])


TITLE_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "as",
        "at",
        "by",
        "for",
        "from",
        "in",
        "into",
        "of",
        "on",
        "or",
        "the",
        "to",
        "using",
        "via",
        "with",
    }
)

BIBTEX_ENTRY_RE = re.compile(r"@\s*[A-Za-z]+\s*\{\s*([^,\s]+)\s*,", re.MULTILINE)
BIBTEX_FIELD_RE = re.compile(
    r"^\s*([A-Za-z][A-Za-z0-9_-]*)\s*=\s*[{'\"](?P<value>.*?)[}'\"]\s*,?\s*$",
    re.MULTILINE,
)


def _safe_source_slug_part(value: str, *, separator: str = "-") -> str:
    text = (
        unicodedata.normalize("NFKD", value.strip().lower())
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    text = re.sub(r"\\[a-zA-Z]+\*?", " ", text)
    text = text.replace("$", " ")
    text = re.sub(r"[{}\\^]", " ", text)
    text = re.sub(r"[^a-z0-9]+", separator, text)
    text = re.sub(rf"{re.escape(separator)}+", separator, text)
    return text.strip(separator)


def _safe_citation_key(value: str) -> str:
    text = (
        unicodedata.normalize("NFKD", value.strip())
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    if not text:
        return ""
    text = re.sub(r"\\[a-zA-Z]+\*?", "", text)
    text = text.replace("$", "")
    text = re.sub(r"[{}\\^]", "", text)
    text = re.sub(r"[^A-Za-z0-9_.+-]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-._")
    return text


def _bibtex_entry_key(bibtex: str) -> str:
    match = BIBTEX_ENTRY_RE.search(bibtex or "")
    return _safe_citation_key(match.group(1)) if match else ""


def _bibtex_field(bibtex: str, field_name: str) -> str:
    for match in BIBTEX_FIELD_RE.finditer(bibtex or ""):
        if match.group(1).lower() == field_name.lower():
            return " ".join(match.group("value").split())
    return ""


def _first_author_from_bibtex(bibtex: str) -> str:
    authors = _bibtex_field(bibtex, "author")
    if not authors:
        return ""
    return authors.split(" and ", 1)[0].strip()


def _paper_author_token(authors: str, bibtex: str) -> str:
    first_author = (authors or "").split(",", 1)[
        0
    ].strip() or _first_author_from_bibtex(bibtex)
    if not first_author:
        return "unknown"
    if "," in first_author:
        surname = first_author.split(",", 1)[0]
    else:
        parts = first_author.split()
        surname = parts[-1] if parts else first_author
    return _safe_source_slug_part(surname, separator="-") or "unknown"


def _paper_year_token(year: str, bibtex: str) -> str:
    match = re.search(r"\d{4}", str(year or "")) or re.search(
        r"\d{4}", _bibtex_field(bibtex, "year")
    )
    return match.group(0) if match else "nodate"


def _paper_very_short_title(title: str, bibtex: str, max_words: int = 3) -> str:
    title_text = title.strip() or _bibtex_field(bibtex, "title")
    title_text = (
        unicodedata.normalize("NFKD", title_text)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    tokens = [
        token
        for token in re.split(
            r"[^A-Za-z0-9]+", re.sub(r"\\[a-zA-Z]+\*?", " ", title_text).lower()
        )
        if len(token) >= 2 and token not in TITLE_STOP_WORDS
    ]
    return "-".join(tokens[:max_words]) or "untitled"


def paper_slugify(
    title: str,
    *,
    citation_key: str = "",
    authors: str = "",
    year: str = "",
    bibtex: str = "",
) -> str:
    """Generate a paper page slug from citationKey or author_year_veryshorttitle."""
    key = _safe_citation_key(citation_key) or _bibtex_entry_key(bibtex)
    if key:
        return key
    author = _paper_author_token(authors, bibtex)
    year_part = _paper_year_token(year, bibtex)
    short_title = _paper_very_short_title(title, bibtex)
    return f"{author}_{year_part}_{short_title}"


# ---------------------------------------------------------------------------
# Wiki init
# ---------------------------------------------------------------------------


def init_wiki(wiki_root: str) -> None:
    """Initialize wiki directory structure with all entity dirs and graph/.

    Creates:
      - 9 entity directories (papers, concepts, topics, people, ideas, experiments, claims, Summary, foundations)
      - graph/ with empty edges.jsonl, citations.jsonl, context_brief.md, open_questions.md
      - log/ for weekly audit log files
      - independent experiment/output roots
      - index.md (if it doesn't exist)
    """
    root = Path(wiki_root)

    # Entity directories
    directories = [content_directory(root, d) for d in [*ENTITY_DIRS, "outputs"]]
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)

    # Derived graph directory
    graph = root / DERIVED_DIR
    graph.mkdir(parents=True, exist_ok=True)

    # Audit log directory
    (root / LOG_DIR).mkdir(parents=True, exist_ok=True)

    # Seed files (only if they don't already exist)
    _write_if_missing(root / "index.md", _initial_index())
    _write_if_missing(graph / "edges.jsonl", "")
    _write_if_missing(graph / "citations.jsonl", "")
    _write_if_missing(
        graph / "context_brief.md",
        "# Query Pack\n\n_Auto-generated compressed context. Do not edit._\n",
    )
    _write_if_missing(
        graph / "open_questions.md",
        "# Gap Map\n\n_Auto-generated open questions. Do not edit._\n",
    )

    append_log(wiki_root, "init | wiki initialized")
    print(json.dumps({"status": "ok", "wiki_root": str(root)}))


def _write_if_missing(path: Path, content: str) -> None:
    if not path.exists():
        path.write_text(content, encoding="utf-8")


def _initial_index() -> str:
    sections = []
    for entity in ENTITY_DIRS:
        sections.append(f"{entity}:")
    return "# Wiki Index\n\n" + "\n".join(sections) + "\n"


# ---------------------------------------------------------------------------
# Edge and citation management
# ---------------------------------------------------------------------------


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _truthy(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}
    return bool(value)


def _node_kind(node_id: str) -> str:
    return node_id.split("/", 1)[0] if "/" in node_id else ""


def _validate_node_refs(root: Path, *node_ids: str) -> list[str]:
    warnings: list[str] = []
    for node_id in node_ids:
        if "/" in node_id:
            entity_path = content_path(root, f"{node_id}.md")
            if not entity_path.exists():
                warnings.append(f"{node_id}.md not found")
    return warnings


def _semantic_edge_warnings(
    edge_type: str, from_id: str, to_id: str, confidence: str = "", evidence: str = ""
) -> list[str]:
    warnings: list[str] = []
    from_kind = _node_kind(from_id)
    to_kind = _node_kind(to_id)

    if not edge_endpoint_matches(edge_type, from_kind, to_kind):
        expected_from = edge_expected_endpoint(edge_type, "from")
        expected_to = edge_expected_endpoint(edge_type, "to")
        warnings.append(
            f"{edge_type} should connect {expected_from}/* -> {expected_to}/*"
        )
    if (
        edge_expected_endpoint(edge_type, "from") == "papers"
        and edge_expected_endpoint(edge_type, "to") == "papers"
        and from_id == to_id
    ):
        warnings.append(f"{edge_type} should not connect a paper to itself")
    if edge_requires_confidence(edge_type) and not confidence:
        warnings.append(f"{edge_type} should include confidence=high|medium|low")
    if edge_requires_confidence(edge_type) and not evidence.strip():
        warnings.append(f"{edge_type} should include evidence text")
    return warnings


def _semantic_edge_errors(
    edge_type: str, from_id: str, to_id: str, confidence: str = "", evidence: str = ""
) -> list[str]:
    """Hard validation for new writes. Legacy graph rows remain lint-readable."""
    errors: list[str] = []
    from_kind = _node_kind(from_id)
    to_kind = _node_kind(to_id)

    if edge_is_legacy_for_endpoint(edge_type, from_kind, to_kind):
        errors.append(edge_legacy_replacement_message(edge_type, from_kind, to_kind))
    if not edge_endpoint_matches(edge_type, from_kind, to_kind):
        expected_from = edge_expected_endpoint(edge_type, "from")
        expected_to = edge_expected_endpoint(edge_type, "to")
        errors.append(f"{edge_type} must connect {expected_from}/* -> {expected_to}/*")
    if (
        edge_expected_endpoint(edge_type, "from") == "papers"
        and edge_expected_endpoint(edge_type, "to") == "papers"
        and from_id == to_id
    ):
        errors.append(f"{edge_type} must not connect a paper to itself")
    if edge_requires_confidence(edge_type) and not confidence:
        errors.append(f"{edge_type} requires --confidence high|medium|low")
    if edge_requires_confidence(edge_type) and not evidence.strip():
        errors.append(f"{edge_type} requires --evidence text")
    return errors


def _canonical_edge_ids(
    from_id: str, to_id: str, edge_type: str, symmetric: bool = False
) -> tuple[str, str, bool, str]:
    is_symmetric = symmetric or edge_is_symmetric(edge_type)
    if is_symmetric and not edge_is_symmetric(edge_type):
        return (
            from_id,
            to_id,
            False,
            f"symmetric is only valid for {sorted(SYMMETRIC_EDGE_TYPES)}",
        )
    if is_symmetric:
        left, right = sorted([from_id, to_id])
        return left, right, True, ""
    return from_id, to_id, False, ""


def _edge_key(edge: dict) -> tuple[str, str, str]:
    from_id = str(edge.get("from", ""))
    to_id = str(edge.get("to", ""))
    edge_type = str(edge.get("type", ""))
    if edge.get("symmetric") is True or edge_is_symmetric(edge_type):
        from_id, to_id = sorted([from_id, to_id])
    return from_id, to_id, edge_type


def add_edge(
    wiki_root: str,
    from_id: str,
    to_id: str,
    edge_type: str,
    evidence: str = "",
    confidence: str = "",
    symmetric: bool = False,
) -> None:
    """Append a typed edge to graph/edges.jsonl with dedup and entity validation."""
    if edge_type not in VALID_EDGE_TYPES:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": f"Unknown edge type '{edge_type}'. Valid: {sorted(VALID_EDGE_TYPES)}",
                }
            )
        )
        sys.exit(1)
    if confidence and confidence not in EDGE_CONFIDENCE_VALUES:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": f"Unknown confidence '{confidence}'. Valid: {sorted(EDGE_CONFIDENCE_VALUES)}",
                }
            )
        )
        sys.exit(1)

    from_id, to_id, is_symmetric, error = _canonical_edge_ids(
        from_id, to_id, edge_type, symmetric
    )
    if error:
        print(json.dumps({"status": "error", "message": error}))
        sys.exit(1)

    root = Path(wiki_root)
    edges_path = root / DERIVED_DIR / "edges.jsonl"
    edges_path.parent.mkdir(parents=True, exist_ok=True)

    errors = _semantic_edge_errors(edge_type, from_id, to_id, confidence, evidence)
    if errors:
        print(json.dumps({"status": "error", "errors": errors}, ensure_ascii=False))
        sys.exit(1)

    warnings = _validate_node_refs(root, from_id, to_id)
    warnings.extend(
        _semantic_edge_warnings(edge_type, from_id, to_id, confidence, evidence)
    )
    for msg in warnings:
        print(msg, file=sys.stderr)

    # Dedup: check existing edges
    target_key = _edge_key(
        {
            "from": from_id,
            "to": to_id,
            "type": edge_type,
            "symmetric": is_symmetric,
        }
    )
    if edges_path.exists():
        for line in edges_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if _edge_key(e) == target_key:
                result: dict = {
                    "status": "exists",
                    "message": f"{from_id} --{edge_type}--> {to_id}",
                }
                if warnings:
                    result["warnings"] = warnings
                print(json.dumps(result))
                return

    edge = {
        "from": from_id,
        "to": to_id,
        "type": edge_type,
        "evidence": evidence,
        "date": _today(),
    }
    if confidence:
        edge["confidence"] = confidence
    if is_symmetric:
        edge["symmetric"] = True

    with open(edges_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(edge, ensure_ascii=False) + "\n")

    result2: dict = {"status": "ok", "edge": f"{from_id} --{edge_type}--> {to_id}"}
    if warnings:
        result2["warnings"] = warnings
    print(json.dumps(result2))


def apply_legacy_add_edge_args(
    parser: argparse.ArgumentParser, args: argparse.Namespace, unknown_args: list[str]
) -> list[str]:
    """Accept the old positional add-edge form while preferring named flags."""
    if args.command != "add-edge" or not unknown_args:
        return unknown_args
    if any(part.startswith("-") for part in unknown_args):
        return unknown_args
    if len(unknown_args) != 3:
        return unknown_args

    first, second, third = unknown_args
    if second in VALID_EDGE_TYPES:
        legacy_from, legacy_type, legacy_to = first, second, third
    elif third in VALID_EDGE_TYPES:
        legacy_from, legacy_to, legacy_type = first, second, third
    else:
        return unknown_args

    if args.from_id and args.from_id != legacy_from:
        parser.error(
            "add-edge received both --from and a conflicting positional from_id"
        )
    if args.to_id and args.to_id != legacy_to:
        parser.error("add-edge received both --to and a conflicting positional to_id")
    if args.edge_type and args.edge_type != legacy_type:
        parser.error(
            "add-edge received both --type and a conflicting positional edge_type"
        )

    args.from_id = args.from_id or legacy_from
    args.to_id = args.to_id or legacy_to
    args.edge_type = args.edge_type or legacy_type
    return []


def load_citations(wiki_root: str) -> list[dict]:
    """Load all bibliographic citation rows from citations.jsonl."""
    citations_path = Path(wiki_root) / DERIVED_DIR / "citations.jsonl"
    citations = []
    if not citations_path.exists():
        return citations
    for line in citations_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            citations.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return citations


def add_citation(
    wiki_root: str, from_id: str, to_id: str, source: str = "literature_api"
) -> None:
    """Append a deterministic bibliographic paper citation to graph/citations.jsonl."""
    if source not in CITATION_SOURCES:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": f"Unknown citation source '{source}'. Valid: {sorted(CITATION_SOURCES)}",
                }
            )
        )
        sys.exit(1)

    root = Path(wiki_root)
    citations_path = root / DERIVED_DIR / "citations.jsonl"
    citations_path.parent.mkdir(parents=True, exist_ok=True)

    warnings = _validate_node_refs(root, from_id, to_id)
    if _node_kind(from_id) != "papers" or _node_kind(to_id) != "papers":
        warnings.append("cites should connect papers/* -> papers/*")
    for msg in warnings:
        print(msg, file=sys.stderr)

    if citations_path.exists():
        for line in citations_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                c = json.loads(line)
            except json.JSONDecodeError:
                continue
            if c.get("from") == from_id and c.get("to") == to_id:
                result: dict = {
                    "status": "exists",
                    "citation": f"{from_id} --cites--> {to_id}",
                }
                if warnings:
                    result["warnings"] = warnings
                print(json.dumps(result))
                return

    citation = {
        "from": from_id,
        "to": to_id,
        "type": "cites",
        "source": source,
        "date": _today(),
    }
    with open(citations_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(citation, ensure_ascii=False) + "\n")

    result2: dict = {"status": "ok", "citation": f"{from_id} --cites--> {to_id}"}
    if warnings:
        result2["warnings"] = warnings
    print(json.dumps(result2))


def load_edges(wiki_root: str) -> list[dict]:
    """Load all edges from edges.jsonl."""
    edges_path = Path(wiki_root) / DERIVED_DIR / "edges.jsonl"
    edges = []
    if not edges_path.exists():
        return edges
    for line in edges_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            edges.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return edges


def remap_graph_nodes(wiki_root: str, mapping: dict[str, str]) -> None:
    """Remap reviewed node identities; reject ambiguous collisions before writing.

    Matching rows may differ only in date. Prefer the existing canonical row
    in that case. Preserve unrelated rows and custom metadata. Each file is
    replaced atomically, but this operation does not lock concurrent writers.
    """
    root = Path(wiki_root).resolve()
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("Expected a nonempty old-node -> canonical-node mapping")
    for old, new in mapping.items():
        for node in (old, new):
            if not isinstance(node, str) or len(node.split("/")) != 2:
                raise ValueError(f"Invalid node id: {node!r}")
            kind, slug = node.split("/")
            if kind not in ENTITY_DIRS or not slug or slug in {".", ".."} or "\\" in slug:
                raise ValueError(f"Invalid node id: {node!r}")
        if old.split("/")[0] != new.split("/")[0] or old == new or new in mapping:
            raise ValueError(f"Expected a same-kind, non-chained mapping: {old} -> {new}")
        destination = content_path(root, new + ".md")
        if not destination.is_file():
            raise ValueError(f"Canonical page does not exist inside wiki: {new}")

    updates = []
    remapped = deduplicated = 0
    for name in ("edges.jsonl", "citations.jsonl"):
        path = root / DERIVED_DIR / name
        if not path.exists():
            continue
        original = path.read_bytes()
        entries = []
        for line in original.decode("utf-8").splitlines():
            if not line.strip():
                entries.append((None, line, False))
                continue
            row = json.loads(line)
            if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ("from", "to", "type")):
                raise ValueError(f"Invalid graph row in {name}")
            changed = row["from"] in mapping or row["to"] in mapping
            if changed:
                row = {**row, "from": mapping.get(row["from"], row["from"]),
                       "to": mapping.get(row["to"], row["to"])}
                if edge_is_symmetric(row["type"]) or row.get("symmetric") is True:
                    row["from"], row["to"] = sorted([row["from"], row["to"]])
                remapped += 1
            entries.append((row, line, changed))
        affected = {_edge_key(row) for row, _, changed in entries if changed}
        selected = {}
        for index, (row, _, changed) in enumerate(entries):
            if row is None or _edge_key(row) not in affected:
                continue
            key = _edge_key(row)
            if key in selected:
                previous = entries[selected[key]][0]
                if {k: v for k, v in row.items() if k != "date"} != {k: v for k, v in previous.items() if k != "date"}:
                    raise ValueError(f"Conflicting graph metadata for {key}; reconcile explicitly first")
                if not changed and entries[selected[key]][2]:
                    selected[key] = index
                deduplicated += 1
            else:
                selected[key] = index
        output = []
        for index, (row, line, changed) in enumerate(entries):
            if row is not None and _edge_key(row) in affected and selected[_edge_key(row)] != index:
                continue
            output.append(json.dumps(row, ensure_ascii=False) if changed else line)
        if any(changed for _, _, changed in entries):
            updates.append((path, original, ("\n".join(output) + "\n").encode("utf-8")))
    for path, original, _ in updates:
        if path.read_bytes() != original:
            raise ValueError(f"Graph changed during planning: {path}")
    for path, original, content in updates:
        fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".remap-")
        try:
            with os.fdopen(fd, "wb") as stream:
                Path(temporary).chmod(path.stat().st_mode & 0o777)
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            if path.read_bytes() != original:
                raise ValueError(f"Graph changed during update: {path}")
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    print(json.dumps({"status": "ok", "remapped": remapped, "deduplicated": deduplicated}))


def dedup_edges(wiki_root: str) -> None:
    """Deduplicate edges.jsonl by canonical (from, to, type), keeping first occurrence.

    Removes repeated rows while preserving the original order of unique edges.
    """
    edges_path = Path(wiki_root) / DERIVED_DIR / "edges.jsonl"
    if not edges_path.exists():
        print(json.dumps({"status": "ok", "kept": 0, "removed": 0}))
        return

    lines = edges_path.read_text(encoding="utf-8").splitlines()
    seen: set[tuple[str, str, str]] = set()
    kept: list[str] = []
    removed = 0

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            e = json.loads(stripped)
            edge_type = str(e.get("type", ""))
            if edge_is_symmetric(edge_type) or e.get("symmetric") is True:
                e["from"], e["to"] = sorted(
                    [str(e.get("from", "")), str(e.get("to", ""))]
                )
                e["symmetric"] = True
            triple = _edge_key(e)
            if triple not in seen:
                seen.add(triple)
                kept.append(json.dumps(e, ensure_ascii=False))
            else:
                removed += 1
        except json.JSONDecodeError:
            kept.append(stripped)  # preserve malformed lines

    edges_path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    print(json.dumps({"status": "ok", "kept": len(kept), "removed": removed}))


def set_edge_confidence(
    wiki_root: str, from_id: str, to_id: str, edge_type: str, confidence: str
) -> None:
    """Set confidence on an existing semantic edge."""
    if edge_type not in VALID_EDGE_TYPES:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": f"Unknown edge type '{edge_type}'. Valid: {sorted(VALID_EDGE_TYPES)}",
                }
            )
        )
        sys.exit(1)
    if confidence not in EDGE_CONFIDENCE_VALUES:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": f"Unknown confidence '{confidence}'. Valid: {sorted(EDGE_CONFIDENCE_VALUES)}",
                }
            )
        )
        sys.exit(1)

    from_id, to_id, _, error = _canonical_edge_ids(from_id, to_id, edge_type, False)
    if error:
        print(json.dumps({"status": "error", "message": error}))
        sys.exit(1)

    edges_path = Path(wiki_root) / DERIVED_DIR / "edges.jsonl"
    if not edges_path.exists():
        print(json.dumps({"status": "error", "message": "edges.jsonl not found"}))
        sys.exit(1)

    target_key = _edge_key({"from": from_id, "to": to_id, "type": edge_type})
    changed = False
    updated_lines: list[str] = []
    for line in edges_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            edge = json.loads(stripped)
        except json.JSONDecodeError:
            updated_lines.append(stripped)
            continue
        if _edge_key(edge) == target_key:
            edge["confidence"] = confidence
            changed = True
            updated_lines.append(json.dumps(edge, ensure_ascii=False))
        else:
            updated_lines.append(stripped)

    if not changed:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": f"edge not found: {from_id} --{edge_type}--> {to_id}",
                }
            )
        )
        sys.exit(1)

    edges_path.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "ok",
                "edge": f"{from_id} --{edge_type}--> {to_id}",
                "confidence": confidence,
            }
        )
    )


def set_edge_evidence(
    wiki_root: str,
    from_id: str,
    to_id: str,
    edge_type: str,
    evidence: str,
    expected_evidence: str | None = None,
) -> None:
    """Replace evidence on one existing edge, preserving identity and metadata."""
    def fail(message: str) -> None:
        print(json.dumps({"status": "error", "message": message}))
        raise SystemExit(1)

    if edge_type not in VALID_EDGE_TYPES:
        fail(f"Unknown edge type: {edge_type}")
    if not evidence.strip():
        fail("evidence must not be empty")
    from_id, to_id, _, error = _canonical_edge_ids(from_id, to_id, edge_type, False)
    if error:
        fail(error)
    path = Path(wiki_root) / DERIVED_DIR / "edges.jsonl"
    if not path.is_file():
        fail("edges.jsonl not found")
    original = path.read_bytes()
    try:
        parts = original.decode("utf-8").split("\n")
        lines = [part + "\n" for part in parts[:-1]]
        if parts[-1]:
            lines.append(parts[-1])
    except UnicodeError:
        fail("edges.jsonl is not valid UTF-8; no changes made")
    key = _edge_key({"from": from_id, "to": to_id, "type": edge_type})
    matches = []
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            edge = json.loads(line)
        except json.JSONDecodeError:
            fail(f"Invalid JSON on edges.jsonl line {index + 1}; no changes made")
        if not isinstance(edge, dict):
            fail(f"Expected an edge object on line {index + 1}; no changes made")
        if _edge_key(edge) == key:
            matches.append((index, edge))
    if len(matches) != 1:
        fail(f"Expected one existing edge, found {len(matches)}: {from_id} --{edge_type}--> {to_id}")
    index, edge = matches[0]
    previous = edge.get("evidence", "")
    if expected_evidence is not None and previous != expected_evidence:
        fail("Existing evidence differs from --expected-evidence; no changes made")
    changed = previous != evidence
    if changed:
        edge["evidence"] = evidence
        ending = "\r\n" if lines[index].endswith("\r\n") else "\n" if lines[index].endswith("\n") else ""
        lines[index] = json.dumps(edge, ensure_ascii=False) + ending
        fd, tmp_name = tempfile.mkstemp(prefix=".edges-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                Path(tmp_name).chmod(path.stat().st_mode & 0o777)
                stream.write("".join(lines).encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            if path.read_bytes() != original:
                fail("edges.jsonl changed during update; no changes made")
            os.replace(tmp_name, path)
        finally:
            Path(tmp_name).unlink(missing_ok=True)
    print(json.dumps({"status": "ok", "edge": f"{from_id} --{edge_type}--> {to_id}",
                      "changed": changed, "previous_evidence": previous,
                      "evidence": evidence}, ensure_ascii=False))


def remove_edge(
    wiki_root: str, from_id: str, to_id: str, edge_type: str, expected_evidence: str
) -> None:
    """Remove one exact edge after validating the complete file and evidence."""
    def fail(message: str) -> None:
        print(json.dumps({"status": "error", "message": message}))
        raise SystemExit(1)

    if edge_type not in VALID_EDGE_TYPES:
        fail(f"Unknown edge type: {edge_type}")
    from_id, to_id, _, error = _canonical_edge_ids(from_id, to_id, edge_type, False)
    if error:
        fail(error)
    path = Path(wiki_root) / DERIVED_DIR / "edges.jsonl"
    if not path.is_file():
        fail("edges.jsonl not found")
    original = path.read_bytes()
    try:
        lines = original.decode("utf-8").splitlines(keepends=True)
        rows = [(i, json.loads(line)) for i, line in enumerate(lines) if line.strip()]
    except (UnicodeError, json.JSONDecodeError):
        fail("Invalid UTF-8 or JSON in edges.jsonl; no changes made")
    if any(not isinstance(row, dict) for _, row in rows):
        fail("Expected edge objects; no changes made")
    key = _edge_key({"from": from_id, "to": to_id, "type": edge_type})
    matches = [(i, row) for i, row in rows if _edge_key(row) == key]
    if len(matches) != 1:
        fail(f"Expected one existing edge, found {len(matches)}; no changes made")
    index, edge = matches[0]
    if edge.get("evidence", "") != expected_evidence:
        fail("Existing evidence differs from --expected-evidence; no changes made")
    del lines[index]
    fd, tmp_name = tempfile.mkstemp(prefix=".edges-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            Path(tmp_name).chmod(path.stat().st_mode & 0o777)
            stream.write("".join(lines).encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        if path.read_bytes() != original:
            fail("edges.jsonl changed during update; no changes made")
        os.replace(tmp_name, path)
    finally:
        Path(tmp_name).unlink(missing_ok=True)
    print(json.dumps({"status": "ok", "removed": edge}, ensure_ascii=False))


def dedup_citations(wiki_root: str) -> None:
    """Deduplicate citations.jsonl by (from, to), keeping first occurrence."""
    citations_path = Path(wiki_root) / DERIVED_DIR / "citations.jsonl"
    if not citations_path.exists():
        print(json.dumps({"status": "ok", "kept": 0, "removed": 0}))
        return

    lines = citations_path.read_text(encoding="utf-8").splitlines()
    seen: set[tuple[str, str]] = set()
    kept: list[str] = []
    removed = 0

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            c = json.loads(stripped)
            key = (str(c.get("from", "")), str(c.get("to", "")))
            if key not in seen:
                seen.add(key)
                kept.append(stripped)
            else:
                removed += 1
        except json.JSONDecodeError:
            kept.append(stripped)

    citations_path.write_text(
        "\n".join(kept) + ("\n" if kept else ""), encoding="utf-8"
    )
    print(json.dumps({"status": "ok", "kept": len(kept), "removed": removed}))


def prune_dangling_graph(wiki_root: str) -> None:
    """Remove derived graph rows whose from/to entity page no longer exists."""
    root = Path(wiki_root)

    def endpoint_exists(node_id: object) -> bool:
        if not isinstance(node_id, str) or "/" not in node_id:
            return False
        entity_dir, slug = node_id.split("/", 1)
        return bool(entity_dir and slug) and content_path(root, f"{entity_dir}/{slug}.md").exists()

    def prune(path: Path) -> int:
        if not path.exists():
            return 0
        kept: list[str] = []
        removed = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                row = json.loads(stripped)
            except json.JSONDecodeError:
                kept.append(stripped)
                continue
            if endpoint_exists(row.get("from")) and endpoint_exists(row.get("to")):
                kept.append(stripped)
            else:
                removed += 1
        path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
        return removed

    graph_dir = root / DERIVED_DIR
    edges_removed = prune(graph_dir / "edges.jsonl")
    citations_removed = prune(graph_dir / "citations.jsonl")
    print(
        json.dumps(
            {
                "status": "ok",
                "edges_removed": edges_removed,
                "citations_removed": citations_removed,
            }
        )
    )


# ---------------------------------------------------------------------------
# Query pack generation
# ---------------------------------------------------------------------------


def rebuild_context_brief(wiki_root: str, max_chars: int = 8000) -> None:
    """Backward-compatible alias for ``compile_context --for general``."""
    compile_context(wiki_root, "general", max_chars)


# ---------------------------------------------------------------------------
# Gap map generation
# ---------------------------------------------------------------------------

_GAP_ITEM_MARKUP = re.compile(
    r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)"  # Inline code delimited by matching backtick runs.
    r"|\\[\\`\[]"  # Escaped punctuation that would otherwise start code or a link.
    r"|(?P<local_link>\[\[#(?!#)[^\[\]\n]+\]\])"
)


def rebuild_open_questions(wiki_root: str) -> None:
    """Scan wiki pages for open questions / research gaps and write open_questions.md.

    Sources:
      - papers/: ## Open questions section
      - topics/: ## Research gaps and ## Open problems sections
      - concepts/: ## Open problems section
      - claims/: status == 'proposed' or 'weakly_supported'
    """
    root = Path(wiki_root).resolve()
    configured_vault = active_content_paths().root_dir
    vault_root = configured_vault.resolve() if configured_vault else root
    if not root.is_relative_to(vault_root):
        vault_root = root
    gaps: list[str] = []

    for source_type, section in (
        ("paper", "Open questions"),
        ("topic", "Research gaps"),
        ("topic", "Open problems"),
        ("concept", "Open problems"),
    ):
        _collect_section_items(root / f"{source_type}s", section, gaps, source_type, vault_root)

    # From claims: under-supported claims
    claims_dir = root / "claims"
    if claims_dir.exists():
        for f in sorted(markdown_pages(claims_dir)):
            fm = _parse_frontmatter(f)
            status = fm.get("status", "")
            if status in ("proposed", "weakly_supported"):
                title = fm.get("title", f.stem)
                gaps.append(f"- [claim/{f.stem}] {title} (status: {status})")

    # Write
    content = "# Gap Map\n\n_Auto-generated open questions. Do not edit._\n\n"
    if gaps:
        content += "\n".join(gaps) + "\n"
    else:
        content += "_No gaps detected yet._\n"

    gap_path = root / DERIVED_DIR / "open_questions.md"
    gap_path.write_text(content, encoding="utf-8")
    print(json.dumps({"status": "ok", "gaps": len(gaps)}))


def _collect_section_items(
    directory: Path, section_name: str, out: list[str], source_type: str, vault_root: Path
) -> None:
    """Extract bullet items from a named markdown section across all files in a dir."""
    if not directory.exists():
        return
    for f in sorted(markdown_pages(directory)):
        # Use the full vault-relative path because prepared sources can share the filename.
        source_page = f.resolve().relative_to(vault_root).with_suffix("").as_posix()
        content = f.read_text(encoding="utf-8")
        lines = content.split("\n")
        in_section = False
        for line in lines:
            # Detect section header (## Open questions, ## Research gaps, etc.)
            if re.match(rf"^##\s+{re.escape(section_name)}\s*$", line, re.IGNORECASE):
                in_section = True
                continue
            # Stop at next section header
            if in_section and re.match(r"^##\s+", line):
                break
            # Collect bullet items
            if in_section and line.strip().startswith("-"):
                item = line.strip().lstrip("- ").strip()
                if item:
                    # Relative anchors must still point to the source page in the gap map.
                    item = _GAP_ITEM_MARKUP.sub(
                        lambda match: f"[[{source_page}{match[0][2:]}" if match["local_link"] else match[0],
                        item,
                    )
                    out.append(f"- [{source_type}/{f.stem}] {item}")


# ---------------------------------------------------------------------------
# Entity search: find
# ---------------------------------------------------------------------------

_COMPARE_RE = re.compile(r"^([<>]=?|!=)(.+)$")


def _match_filter(actual, pattern_str: str) -> bool:
    """Check if *actual* matches *pattern_str* (supports <, >, <=, >=, !=)."""
    m = _COMPARE_RE.match(pattern_str)
    if m:
        op, threshold_s = m.group(1), m.group(2)
        try:
            threshold = float(threshold_s)
            actual_num = (
                float(actual) if not isinstance(actual, (int, float)) else actual
            )
        except (ValueError, TypeError):
            return False
        if op == "<":
            return actual_num < threshold
        if op == ">":
            return actual_num > threshold
        if op == "<=":
            return actual_num <= threshold
        if op == ">=":
            return actual_num >= threshold
        if op == "!=":
            return actual_num != threshold
    # Exact string match
    return str(actual) == pattern_str


def find_entities(
    wiki_root: str, entity_type: str, filters: list[tuple[str, str]]
) -> None:
    """Search entities of a given type by slug or frontmatter field filters."""
    root = Path(wiki_root)
    entity_dir = content_directory(root, entity_type)

    if not entity_dir.exists():
        print(json.dumps([]))
        return

    results: list[dict] = []
    for f in sorted(markdown_pages(entity_dir)):
        fm = _parse_frontmatter(f)
        if not fm:
            continue
        record = {"slug": f.stem, **fm}

        match = True
        for field, pattern in filters:
            val = record.get(field)
            if val is None:
                match = False
                break
            # If val is a list, check if pattern is in the list
            if isinstance(val, list):
                if pattern not in [str(x) for x in val]:
                    match = False
                    break
            elif not _match_filter(val, pattern):
                match = False
                break

        if match:
            results.append(record)

    print(_json_dumps(results, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Semantic dedup: find-similar-concept / find-similar-claim
# ---------------------------------------------------------------------------
#
# These two queries answer the question: "before I create a new concept/claim
# with this title, does the wiki already have one that means the same thing?"
#
# They are deterministic (no LLM) and use only token-level matching, but they
# are tuned for high recall — the LLM caller does the final semantic judgment
# from a small ranked list. Designed to be invoked from /ingest BEFORE any
# concept or claim is created, to prevent the "subagent A and subagent B both
# create textual-gradient-descent under different slugs" failure mode.
#
# find-similar-concept ALSO scans wiki/foundations/ so that /ingest cannot
# accidentally create a concept that duplicates an existing foundation page
# (foundations are seeded by /prefill with their own title + aliases). A
# foundation hit is marked with entity_type="foundation" in the output so the
# caller can route to "reference instead of create" rather than merging.
#
# Score calibration:
#   1.00  exact normalized match (case + stop-words ignored)
#   0.85  one phrase fully contains the other (after normalization)
#   0.40-0.84  Jaccard similarity of content tokens, scaled
#   < 0.40  not returned
#
# Both functions return a JSON list sorted descending by score so the LLM can
# scan the top-k. Empty list means "safe to create a new entity".


def _normalize_text(text: str) -> str:
    """Lowercase + strip punctuation + collapse whitespace. Used for phrase match."""
    text = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return " ".join(text.split())


def _content_tokens(text: str) -> set[str]:
    """Tokenize text into a set of content words (drop stop words and short tokens).

    Used for Jaccard similarity. The same tokenizer is used on both sides of
    each comparison so the result is symmetric.
    """
    if not text:
        return set()
    text = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    tokens = set()
    for w in text.split():
        if len(w) >= 3 and w not in STOP_WORDS:
            tokens.add(w)
    return tokens


_CLAIM_CANONICAL_MAP = {
    "outperform": "beat",
    "outperforms": "beat",
    "outperformed": "beat",
    "outperforming": "beat",
    "beats": "beat",
    "beaten": "beat",
    "exceed": "beat",
    "exceeds": "beat",
    "exceeded": "beat",
    "surpass": "beat",
    "surpasses": "beat",
    "surpassed": "beat",
    "improve": "beat",
    "improves": "beat",
    "improved": "beat",
    "improvement": "beat",
    "improvements": "beat",
    "better": "beat",
    "best": "beat",
    "achieve": "beat",
    "achieves": "beat",
    "achieved": "beat",
    "produce": "produce",
    "produces": "produce",
    "produced": "produce",
    "producing": "produce",
    "production": "produce",
    "generate": "produce",
    "generates": "produce",
    "generated": "produce",
    "generating": "produce",
    "generation": "produce",
    "optimize": "produce",
    "optimizes": "produce",
    "optimized": "produce",
    "optimizing": "produce",
    "optimization": "produce",
    "discover": "produce",
    "discovers": "produce",
    "discovered": "produce",
    "create": "produce",
    "creates": "produce",
    "created": "produce",
    "human": "human",
    "humans": "human",
    "manual": "human",
    "manually": "human",
    "expert": "human",
    "experts": "human",
    "expertly": "human",
    "handwritten": "human",
    "handcrafted": "human",
    "prompts": "prompt",
    "instructions": "instruction",
    "models": "model",
    "papers": "paper",
    "methods": "method",
    "results": "result",
    "tasks": "task",
    "datasets": "dataset",
    "benchmarks": "benchmark",
    "experiments": "experiment",
    "claims": "claim",
    "concepts": "concept",
    "llms": "llm",
    "lms": "llm",
}


def _claim_tokens(text: str) -> set[str]:
    """Tokenize a claim title with synonym canonicalization (claims only)."""
    return {_CLAIM_CANONICAL_MAP.get(t, t) for t in _content_tokens(text)}


def _phrase_match_score(a: str, b: str) -> float:
    """Score two short phrases (titles, aliases) for semantic similarity.

    Returns 0.0 - 1.0. Score floor for return is 0.4 (lower → caller drops it).
    """
    if not a or not b:
        return 0.0
    na, nb = _normalize_text(a), _normalize_text(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if na in nb or nb in na:
        shorter = na if len(na) < len(nb) else nb
        if len(shorter.split()) >= 2:
            return 0.85
    ta, tb = _content_tokens(a), _content_tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    if union == 0:
        return 0.0
    j = inter / union
    if j >= 0.7:
        return j
    if j >= 0.4:
        return 0.4 + (j - 0.4) * 0.5
    return 0.0


def _scan_entity_dir_for_similar(
    entity_dir: Path, entity_type: str, candidate_names: list[str]
) -> list[dict]:
    """Scan one directory for concept-shaped entities similar to the candidate.

    Works for both concepts/ and foundations/ because both carry title + aliases.
    Returns match dicts tagged with entity_type so the caller can branch on it.
    """
    if not entity_dir.exists():
        return []
    matches: list[dict] = []
    for f in sorted(markdown_pages(entity_dir)):
        fm = _parse_frontmatter(f)
        if not fm:
            continue
        existing_title = fm.get("title", "") or ""
        existing_aliases = fm.get("aliases", []) or []
        if not isinstance(existing_aliases, list):
            existing_aliases = []
        existing_names = [existing_title] + [str(a) for a in existing_aliases]

        best_score = 0.0
        best_pair: tuple[str, str] | None = None
        for cn in candidate_names:
            for en in existing_names:
                s = _phrase_match_score(cn, en)
                if s > best_score:
                    best_score = s
                    best_pair = (cn, en)

        if best_score >= 0.40:
            reason = ""
            if best_pair:
                cn, en = best_pair
                if best_score >= 1.0:
                    reason = f"exact normalized match: '{cn}' == '{en}'"
                elif best_score >= 0.85:
                    reason = f"phrase containment: '{cn}' ↔ '{en}'"
                else:
                    reason = f"token overlap (Jaccard): '{cn}' ↔ '{en}'"
            matches.append(
                {
                    "entity_type": entity_type,
                    "slug": f.stem,
                    "title": existing_title,
                    "aliases": [str(a) for a in existing_aliases],
                    "key_papers": fm.get("key_papers", []) or [],
                    "maturity": fm.get("maturity", ""),
                    "score": round(best_score, 3),
                    "match_reason": reason,
                }
            )
    return matches


def find_similar_concept(
    wiki_root: str, candidate_title: str, candidate_aliases: list[str] | None = None
) -> None:
    """Find existing concepts AND foundations that overlap with the candidate.

    Scans both wiki/concepts/ and wiki/foundations/. Results include an
    entity_type field so the caller can distinguish:
      - entity_type == "foundation" → reference the foundation, do not create
      - entity_type == "concept"    → merge with existing concept

    Output: JSON list of {entity_type, slug, title, aliases, score, match_reason}.
    Empty list means "safe to create a new concept page".
    """
    root = Path(wiki_root)
    candidate_aliases = candidate_aliases or []
    candidate_names = [candidate_title] + [a for a in candidate_aliases if a]

    matches: list[dict] = []
    matches.extend(
        _scan_entity_dir_for_similar(
            root / "foundations", "foundation", candidate_names
        )
    )
    matches.extend(
        _scan_entity_dir_for_similar(root / "concepts", "concept", candidate_names)
    )

    # Sort: foundations with high score first (they're terminal — prefer them),
    # then by score descending.
    def sort_key(m: dict) -> tuple:
        is_found = 0 if m["entity_type"] == "foundation" else 1
        return (is_found, -m["score"])

    matches.sort(key=sort_key)
    print(_json_dumps(matches, ensure_ascii=False, indent=2))


def find_similar_claim(
    wiki_root: str, candidate_title: str, candidate_tags: list[str] | None = None
) -> None:
    """Find existing claims that semantically overlap with the candidate.

    Claims are full propositions; uses canonicalized token Jaccard with a
    tag-overlap tiebreaker. Claims live only in wiki/claims/ (not foundations).

    Output: JSON list of {slug, title, tags, status, confidence, score, match_reason}.
    """
    root = Path(wiki_root)
    claims_dir = root / "claims"
    if not claims_dir.exists():
        print(json.dumps([]))
        return

    candidate_tags_set = {
        t.strip().lower() for t in (candidate_tags or []) if t.strip()
    }
    cand_tokens = _claim_tokens(candidate_title)
    cand_norm = _normalize_text(candidate_title)

    matches: list[dict] = []
    for f in sorted(markdown_pages(claims_dir)):
        fm = _parse_frontmatter(f)
        if not fm:
            continue
        existing_title = fm.get("title", "") or ""
        if not existing_title:
            continue

        ex_tokens = _claim_tokens(existing_title)
        ex_tags = fm.get("tags", []) or []
        ex_tags_set = {str(t).strip().lower() for t in ex_tags if str(t).strip()}
        shared_tags = candidate_tags_set & ex_tags_set if candidate_tags_set else set()

        score = 0.0
        reason = ""
        if cand_norm == _normalize_text(existing_title):
            score = 1.0
            reason = "exact title match"
        elif cand_tokens and ex_tokens:
            ex_norm = _normalize_text(existing_title)
            if len(cand_norm) < len(ex_norm):
                shorter, longer = cand_norm, ex_norm
            else:
                shorter, longer = ex_norm, cand_norm
            if shorter in longer and len(shorter.split()) >= 3:
                score = 0.80
                reason = f"phrase containment: '{shorter}' ⊂ '{longer}'"
            else:
                inter = len(cand_tokens & ex_tokens)
                union = len(cand_tokens | ex_tokens)
                j = inter / union if union else 0.0
                jaccard_floor = 0.30 if shared_tags else 0.45
                if j >= 0.7:
                    score = j
                    reason = f"canonicalized token Jaccard {j:.2f}"
                elif j >= jaccard_floor:
                    score = 0.40 + (j - jaccard_floor) * 0.6
                    reason = f"canonicalized token Jaccard {j:.2f}"

        if score < 0.40:
            continue

        if shared_tags:
            tag_boost = min(0.05 + 0.02 * len(shared_tags), 0.10)
            if score < 1.0:
                score = min(score + tag_boost, 0.95)
            reason += f"; tags shared: {sorted(shared_tags)}"

        matches.append(
            {
                "slug": f.stem,
                "title": existing_title,
                "tags": [str(t) for t in ex_tags],
                "status": fm.get("status", ""),
                "confidence": fm.get("confidence", ""),
                "source_papers": fm.get("source_papers", []) or [],
                "score": round(score, 3),
                "match_reason": reason,
            }
        )

    matches.sort(key=lambda m: -m["score"])
    print(_json_dumps(matches, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Named queries: cross-entity knowledge state
# ---------------------------------------------------------------------------


def query_weak_claims(wiki_root: str, threshold: float = 0.5) -> None:
    """Find claims with low confidence or weak status."""
    root = Path(wiki_root)
    claims_dir = root / "claims"
    if not claims_dir.exists():
        print(json.dumps([]))
        return

    results: list[dict] = []
    for f in sorted(markdown_pages(claims_dir)):
        fm = _parse_frontmatter(f)
        if not fm:
            continue
        status = fm.get("status", "")
        confidence = fm.get("confidence", 1.0)
        try:
            conf_f = float(confidence)
        except (ValueError, TypeError):
            conf_f = 1.0

        evidence = fm.get("evidence", [])
        ev_count = len(evidence) if isinstance(evidence, list) else 0

        if conf_f < threshold or status in ("proposed", "weakly_supported"):
            results.append(
                {
                    "slug": f.stem,
                    "title": fm.get("title", f.stem),
                    "status": status,
                    "confidence": conf_f,
                    "evidence_count": ev_count,
                }
            )

    # Sort by confidence ascending (weakest first)
    results.sort(key=lambda x: x["confidence"])
    print(_json_dumps(results, ensure_ascii=False, indent=2))


def query_evidence_for(wiki_root: str, claim_slug: str) -> None:
    """Trace all evidence connected to a claim (papers, experiments, edges)."""
    root = Path(wiki_root)
    claim_path = root / "claims" / f"{claim_slug}.md"

    if not claim_path.exists():
        print(
            _json_dumps({"status": "error", "message": f"Claim not found: {claim_slug}"})
        )
        sys.exit(1)

    fm = _parse_frontmatter(claim_path)
    edges = load_edges(wiki_root)

    # Evidence from frontmatter
    evidence = fm.get("evidence", [])
    source_papers = fm.get("source_papers", [])

    # Evidence from edges
    edges_in = [e for e in edges if e.get("to") == f"claims/{claim_slug}"]
    edges_out = [e for e in edges if e.get("from") == f"claims/{claim_slug}"]

    supporting = [e for e in edges_in if e.get("type") in ("supports", "tested_by")]
    contradicting = [
        e for e in edges_in if e.get("type") in ("contradicts", "invalidates")
    ]

    # Find linked experiments
    experiments: list[dict] = []
    exp_dir = content_directory(root, "experiments")
    if exp_dir.exists():
        for f in sorted(markdown_pages(exp_dir)):
            exp_fm = _parse_frontmatter(f)
            if reference_slug(exp_fm.get("target_claim")) == claim_slug:
                experiments.append(
                    {
                        "slug": f.stem,
                        "status": exp_fm.get("status", ""),
                        "outcome": exp_fm.get("outcome", ""),
                        "key_result": exp_fm.get("key_result", ""),
                    }
                )

    # Determine net evidence strength
    strong_count = sum(
        1
        for e in (evidence if isinstance(evidence, list) else [])
        if isinstance(e, dict) and e.get("strength") == "strong"
    )
    total_count = len(evidence) if isinstance(evidence, list) else 0
    if strong_count >= 2:
        net = "strong"
    elif total_count > 0:
        net = "moderate"
    else:
        net = "weak"

    print(
        _json_dumps(
            {
                "claim": {"slug": claim_slug, **fm},
                "source_papers": source_papers,
                "evidence": evidence,
                "supporting": supporting,
                "contradicting": contradicting,
                "experiments": experiments,
                "edges_out": edges_out,
                "net_strength": net,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def query_ready_to_test(wiki_root: str) -> None:
    """Find ideas in proposed status with no linked experiments."""
    root = Path(wiki_root)
    ideas_dir = root / "ideas"
    if not ideas_dir.exists():
        print(json.dumps([]))
        return

    results: list[dict] = []
    for f in sorted(markdown_pages(ideas_dir)):
        fm = _parse_frontmatter(f)
        if not fm:
            continue
        status = fm.get("status", "")
        linked = fm.get("linked_experiments", [])
        if status == "proposed" and not linked:
            results.append(
                {
                    "slug": f.stem,
                    "title": fm.get("title", f.stem),
                    "priority": fm.get("priority", 3),
                    "origin_gaps": fm.get("origin_gaps", []),
                    "domain": fm.get("domain", ""),
                }
            )

    # Sort by priority descending
    results.sort(key=lambda x: x.get("priority", 0), reverse=True)
    print(_json_dumps(results, ensure_ascii=False, indent=2))


def query_orphans(wiki_root: str) -> None:
    """Find entities with no edges in the graph."""
    root = Path(wiki_root)
    edges = load_edges(wiki_root)

    # Collect all nodes referenced in edges
    referenced: set[str] = set()
    for e in edges:
        referenced.add(e.get("from", ""))
        referenced.add(e.get("to", ""))

    # Scan all entity files
    orphans: list[dict] = []
    for entity_type in ENTITY_DIRS:
        entity_dir = content_directory(root, entity_type)
        if not entity_dir.exists():
            continue
        for f in sorted(markdown_pages(entity_dir)):
            node_id = f"{entity_type}/{f.stem}"
            if node_id not in referenced:
                orphans.append({"entity": node_id, "type": entity_type})

    print(json.dumps(orphans, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Graph traversal: neighbors
# ---------------------------------------------------------------------------


def neighbors(
    wiki_root: str,
    node_id: str,
    depth: int = 1,
    edge_types: list[str] | None = None,
    direction: str = "both",
) -> None:
    """BFS traversal from a node in the edge graph.

    Args:
        direction: "both", "incoming", or "outgoing"
    """
    edges = load_edges(wiki_root)

    # Build adjacency lists
    adj_out: dict[str, list[dict]] = defaultdict(list)
    adj_in: dict[str, list[dict]] = defaultdict(list)
    for e in edges:
        etype = e.get("type", "")
        if edge_types and etype not in edge_types:
            continue
        src, dst = e.get("from", ""), e.get("to", "")
        adj_out[src].append(
            {
                "id": dst,
                "edge": etype,
                "direction": "outgoing",
                "evidence": e.get("evidence", ""),
            }
        )
        adj_in[dst].append(
            {
                "id": src,
                "edge": etype,
                "direction": "incoming",
                "evidence": e.get("evidence", ""),
            }
        )
        if e.get("symmetric") is True or edge_is_symmetric(etype):
            adj_out[dst].append(
                {
                    "id": src,
                    "edge": etype,
                    "direction": "symmetric",
                    "evidence": e.get("evidence", ""),
                }
            )
            adj_in[src].append(
                {
                    "id": dst,
                    "edge": etype,
                    "direction": "symmetric",
                    "evidence": e.get("evidence", ""),
                }
            )

    # BFS
    visited: set[str] = {node_id}
    current_level: set[str] = {node_id}
    all_nodes: list[dict] = []

    for _ in range(depth):
        next_level: set[str] = set()
        for nid in current_level:
            if direction in ("both", "outgoing"):
                for neighbor in adj_out.get(nid, []):
                    if neighbor["id"] not in visited:
                        visited.add(neighbor["id"])
                        next_level.add(neighbor["id"])
                        all_nodes.append(neighbor)
            if direction in ("both", "incoming"):
                for neighbor in adj_in.get(nid, []):
                    if neighbor["id"] not in visited:
                        visited.add(neighbor["id"])
                        next_level.add(neighbor["id"])
                        all_nodes.append(neighbor)
        current_level = next_level
        if not current_level:
            break

    print(
        _json_dumps(
            {"center": node_id, "depth": depth, "nodes": all_nodes},
            ensure_ascii=False,
            indent=2,
        )
    )


# ---------------------------------------------------------------------------
# Purpose-driven context compilation
# ---------------------------------------------------------------------------

CONTEXT_BUDGETS = {
    #                Claims  Gaps  Failed  Papers  Experiments  Edges  Stale
    "ideation": (1500, 2000, 2000, 1000, 500, 500, 500),
    "experiment": (2500, 500, 500, 1000, 2500, 500, 0),
    "writing": (2000, 500, 200, 2500, 500, 800, 0),
    "review": (2500, 1000, 500, 1000, 1500, 500, 500),
    "general": (2000, 1500, 1500, 2000, 0, 1000, 0),
}


def _entity_edge_counts(wiki_root: str) -> dict[str, int]:
    """Count edges per entity node for connectivity-based ranking."""
    edges = load_edges(wiki_root)
    counts: dict[str, int] = defaultdict(int)
    for e in edges:
        counts[e.get("from", "")] += 1
        counts[e.get("to", "")] += 1
    return dict(counts)


def compile_context(wiki_root: str, purpose: str, max_chars: int = 8000) -> None:
    """Generate purpose-specific compressed context for downstream skills.

    Replaces the old one-size-fits-all rebuild_context_brief with budget
    allocations tuned per skill category.
    """
    root = Path(wiki_root)
    budgets = CONTEXT_BUDGETS.get(purpose, CONTEXT_BUDGETS["general"])
    b_claims, b_gaps, b_failed, b_papers, b_experiments, b_edges, b_stale = budgets

    edge_counts = _entity_edge_counts(wiki_root)
    sections: list[str] = []

    # 1. Claims summary
    if b_claims > 0:
        claims_dir = root / "claims"
        if claims_dir.exists():
            items: list[tuple[int, str]] = []
            for f in sorted(markdown_pages(claims_dir)):
                fm = _parse_frontmatter(f)
                title = fm.get("title", f.stem)
                status = fm.get("status", "unknown")
                confidence = fm.get("confidence", "?")
                connectivity = edge_counts.get(f"claims/{f.stem}", 0)
                items.append(
                    (connectivity, f"- [{status}] {title} (conf: {confidence})")
                )
            if items:
                items.sort(key=lambda x: x[0], reverse=True)
                text = "\n".join(line for _, line in items)[:b_claims]
                sections.append(f"## Claims ({len(items)} total)\n{text}\n")

    # 2. Gap map snapshot
    if b_gaps > 0:
        gap_path = root / DERIVED_DIR / "open_questions.md"
        if gap_path.exists():
            gap_text = gap_path.read_text(encoding="utf-8")
            body_lines = [
                line for line in gap_text.split("\n") if not line.startswith("#") and line.strip()
            ]
            body = "\n".join(body_lines)
            if body.strip():
                sections.append(f"## Open Gaps\n{body[:b_gaps]}\n")

    # 3. Failed ideas (anti-repetition memory)
    if b_failed > 0:
        ideas_dir = root / "ideas"
        if ideas_dir.exists():
            failed: list[str] = []
            for f in sorted(markdown_pages(ideas_dir)):
                fm = _parse_frontmatter(f)
                status = fm.get("status", "")
                if status in ("failed", "rejected"):
                    title = fm.get("title", f.stem)
                    reason = fm.get("failure_reason", "")
                    line = f"- {title}"
                    if reason:
                        line += f" — {reason}"
                    failed.append(line)
            if failed:
                text = "\n".join(failed)[:b_failed]
                sections.append(f"## Failed Ideas (avoid repeating)\n{text}\n")

    # 4. Paper summaries
    if b_papers > 0:
        papers_dir = root / "papers"
        if papers_dir.exists():
            items2: list[tuple[int, str]] = []
            for f in sorted(markdown_pages(papers_dir)):
                fm = _parse_frontmatter(f)
                title = fm.get("title", f.stem)
                importance = fm.get("importance", "?")
                domain = fm.get("domain", "")
                connectivity = edge_counts.get(f"papers/{f.stem}", 0)
                line = f"- [{importance}] {title}"
                if domain:
                    line += f" ({domain})"
                items2.append((connectivity, line))
            if items2:
                items2.sort(key=lambda x: x[0], reverse=True)
                text = "\n".join(line for _, line in items2[:15])[:b_papers]
                sections.append(f"## Papers ({len(items2)} total)\n{text}\n")

    # 5. Experiment summaries
    if b_experiments > 0:
        exp_dir = content_directory(root, "experiments")
        if exp_dir.exists():
            exp_lines: list[str] = []
            for f in sorted(markdown_pages(exp_dir)):
                fm = _parse_frontmatter(f)
                title = fm.get("title", f.stem)
                status = fm.get("status", "")
                outcome = fm.get("outcome", "")
                target = fm.get("target_claim", "")
                line = f"- [{status}] {title}"
                if target:
                    line += f" → {target}"
                if outcome:
                    line += f" ({outcome})"
                exp_lines.append(line)
            if exp_lines:
                text = "\n".join(exp_lines)[:b_experiments]
                sections.append(f"## Experiments ({len(exp_lines)} total)\n{text}\n")

    # 6. Recent edges
    if b_edges > 0:
        edges = load_edges(wiki_root)
        if edges:
            chain_lines = [
                f"  {e['from']} --{e['type']}--> {e['to']}" for e in edges[-25:]
            ]
            text = "\n".join(chain_lines)[:b_edges]
            sections.append(f"## Recent Relationships ({len(edges)} total)\n{text}\n")

    # 7. Stale entities
    if b_stale > 0:
        from datetime import timedelta

        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        stale_lines: list[str] = []
        for etype in ENTITY_DIRS:
            edir = content_directory(root, etype)
            if not edir.exists():
                continue
            for f in sorted(markdown_pages(edir)):
                fm = _parse_frontmatter(f)
                date_str = (
                    fm.get("date_updated")
                    or fm.get("date_added")
                    or fm.get("date_proposed")
                    or ""
                )
                if isinstance(date_str, str) and date_str:
                    try:
                        d = datetime.strptime(date_str, "%Y-%m-%d").replace(
                            tzinfo=timezone.utc
                        )
                        if d < cutoff:
                            stale_lines.append(f"- {etype}/{f.stem} (last: {date_str})")
                    except ValueError:
                        pass
        if stale_lines:
            text = "\n".join(stale_lines[:10])[:b_stale]
            sections.append(f"## Stale Entities\n{text}\n")

    # Assemble within budget
    header = (
        f"# Query Pack ({purpose})\n\n"
        f"_Auto-generated compressed context. Do not edit._\n\n"
    )
    pack = header
    for s in sections:
        if len(pack) + len(s) <= max_chars:
            pack += s
        else:
            remaining = max_chars - len(pack) - 25
            if remaining > 100:
                pack += s[:remaining] + "\n...(truncated)\n"
            break

    pack_path = root / DERIVED_DIR / "context_brief.md"
    pack_path.parent.mkdir(parents=True, exist_ok=True)
    pack_path.write_text(pack, encoding="utf-8")
    print(json.dumps({"status": "ok", "purpose": purpose, "chars": len(pack)}))


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------


def get_stats(wiki_root: str, as_json: bool = False) -> dict:
    """Collect and print wiki statistics."""
    root = Path(wiki_root)

    def count_md(subdir: str) -> int:
        d = content_directory(root, subdir)
        return len(list(markdown_pages(d))) if d.exists() else 0

    def count_by_field(subdir: str, field: str, value: str) -> int:
        d = content_directory(root, subdir)
        if not d.exists():
            return 0
        count = 0
        for f in markdown_pages(d):
            fm = _parse_frontmatter(f)
            if fm.get(field) == value:
                count += 1
        return count

    stats = {
        "papers": count_md("papers"),
        "concepts": count_md("concepts"),
        "topics": count_md("topics"),
        "people": count_md("people"),
        "ideas": count_md("ideas"),
        "ideas_validated": count_by_field("ideas", "status", "validated"),
        "ideas_failed": count_by_field("ideas", "status", "failed"),
        "experiments": count_md("experiments"),
        "claims": count_md("claims"),
        "claims_supported": count_by_field("claims", "status", "supported"),
        "claims_challenged": count_by_field("claims", "status", "challenged"),
        "summaries": count_md("Summary"),
        "edges": len(load_edges(wiki_root)),
        "citations": len(load_citations(wiki_root)),
    }

    if as_json:
        print(json.dumps(stats, indent=2))
    else:
        print("LLMWiki Stats")
        print(f"  Papers:      {stats['papers']}")
        print(f"  Concepts:    {stats['concepts']}")
        print(f"  Topics:      {stats['topics']}")
        print(f"  People:      {stats['people']}")
        print(
            f"  Ideas:       {stats['ideas']} "
            f"({stats['ideas_validated']} validated, {stats['ideas_failed']} failed)"
        )
        print(f"  Experiments: {stats['experiments']}")
        print(
            f"  Claims:      {stats['claims']} "
            f"({stats['claims_supported']} supported, {stats['claims_challenged']} challenged)"
        )
        print(f"  Summaries:   {stats['summaries']}")
        print(f"  Edges:       {stats['edges']}")
        print(f"  Citations:   {stats['citations']}")

    return stats


# ---------------------------------------------------------------------------
# Maturity assessment
# ---------------------------------------------------------------------------

MATURITY_WARM = {"papers": 5, "claims": 10}
MATURITY_HOT = {"papers": 20, "claims": 40}


def get_maturity(wiki_root: str, as_json: bool = False) -> dict:
    """Assess wiki maturity level (cold/warm/hot) and related metrics."""
    root = Path(wiki_root)

    # Collect stats silently (suppress get_stats output).
    import io as _io

    _old_stdout = sys.stdout
    sys.stdout = _io.StringIO()
    try:
        stats = get_stats(wiki_root, as_json=True)
    finally:
        sys.stdout = _old_stdout

    # Count completed experiments
    exp_completed = 0
    exp_dir = content_directory(root, "experiments")
    if exp_dir.exists():
        for f in markdown_pages(exp_dir):
            fm = _parse_frontmatter(f)
            if fm.get("outcome") == "succeeded":
                exp_completed += 1

    # Check for experiment evidence edges
    edges = load_edges(wiki_root)
    has_experiment_evidence = any(
        e.get("type") in ("supports", "invalidates")
        and str(e.get("from", "")).startswith("experiments/")
        for e in edges
    )

    # Total entities across all dirs
    total_entities = sum(
        stats.get(k, 0)
        for k in (
            "papers",
            "concepts",
            "topics",
            "people",
            "ideas",
            "experiments",
            "claims",
            "summaries",
        )
    )

    # Graph density: edges / max(1, N*(N-1))
    n_edges = stats["edges"]
    max_possible = max(1, total_entities * (total_entities - 1))
    graph_density = round(min(1.0, n_edges / max_possible), 4)

    # Coverage score: weighted sum, capped at 1.0
    coverage_score = round(
        min(
            1.0,
            (
                stats["papers"] / 20 * 0.3
                + stats["claims"] / 40 * 0.3
                + exp_completed / 5 * 0.2
                + n_edges / 50 * 0.2
            ),
        ),
        4,
    )

    # Determine level
    papers = stats["papers"]
    claims = stats["claims"]
    if (
        papers >= MATURITY_HOT["papers"]
        and claims >= MATURITY_HOT["claims"]
        and has_experiment_evidence
    ):
        level = "hot"
    elif papers >= MATURITY_WARM["papers"] and claims >= MATURITY_WARM["claims"]:
        level = "warm"
    else:
        level = "cold"

    result = {
        "level": level,
        "papers": papers,
        "claims": claims,
        "experiments_completed": exp_completed,
        "ideas_total": stats["ideas"],
        "ideas_failed": stats["ideas_failed"],
        "edges": n_edges,
        "graph_density": graph_density,
        "coverage_score": coverage_score,
        "has_experiment_evidence": has_experiment_evidence,
    }

    if as_json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Wiki Maturity: {level}")
        if level == "cold":
            print(
                f"  Papers: {papers}/{MATURITY_WARM['papers']}"
                f" (need {MATURITY_WARM['papers']} for warm)"
            )
            print(
                f"  Claims: {claims}/{MATURITY_WARM['claims']}"
                f" (need {MATURITY_WARM['claims']} for warm)"
            )
        elif level == "warm":
            print(
                f"  Papers: {papers}/{MATURITY_HOT['papers']}"
                f" (need {MATURITY_HOT['papers']} for hot)"
            )
            print(
                f"  Claims: {claims}/{MATURITY_HOT['claims']}"
                f" (need {MATURITY_HOT['claims']} for hot)"
            )
            if not has_experiment_evidence:
                print("  Experiment evidence: missing (needed for hot)")
        else:
            print(
                f"  Papers: {papers} | Claims: {claims}"
                f" | Experiments completed: {exp_completed}"
            )
        print(f"  Coverage: {int(coverage_score * 100)}%")

    return result


# ---------------------------------------------------------------------------
# Lifecycle: transition
# ---------------------------------------------------------------------------

TRANSITIONS: dict[str, dict[str, list[str]]] = {
    "ideas": {
        "proposed": ["in_progress"],
        "in_progress": ["tested"],
        "tested": ["validated", "failed"],
    },
    "experiments": {
        "planned": ["running"],
        "running": ["completed", "abandoned"],
    },
    "claims": {
        "proposed": ["weakly_supported", "challenged"],
        "weakly_supported": ["supported", "challenged", "deprecated"],
        "supported": ["challenged", "deprecated"],
        "challenged": ["weakly_supported", "supported", "deprecated"],
    },
}

# Fields auto-set on transition
AUTO_FIELDS: dict[tuple[str, str], dict[str, str]] = {
    ("ideas", "failed"): {"date_resolved": "_today_"},
    ("ideas", "validated"): {"date_resolved": "_today_"},
    ("experiments", "completed"): {"date_completed": "_today_"},
}


def transition(path: str, new_status: str, reason: str = "") -> None:
    """Enforce lifecycle state transitions with validation."""
    p = Path(path)
    if not p.exists():
        print(json.dumps({"status": "error", "message": f"File not found: {path}"}))
        sys.exit(1)

    # Determine entity type from path
    entity_type = p.parent.name
    paths = active_content_paths()
    if paths.experiment_root is not None and p.resolve().parent == paths.experiment_root.resolve():
        entity_type = "experiments"
    if entity_type not in TRANSITIONS:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": f"No lifecycle rules for entity type '{entity_type}'",
                }
            )
        )
        sys.exit(1)

    fm = _parse_frontmatter(p)
    current_status = fm.get("status", "")
    rules = TRANSITIONS[entity_type]

    if current_status not in rules:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": f"Current status '{current_status}' is terminal or unknown",
                }
            )
        )
        sys.exit(1)

    allowed = rules[current_status]
    if new_status not in allowed:
        print(
            json.dumps(
                {
                    "status": "error",
                    "message": f"Invalid: {current_status} -> {new_status}. "
                    f"Allowed: {allowed}",
                }
            )
        )
        sys.exit(1)

    # Precondition checks
    if entity_type == "ideas" and new_status == "in_progress":
        linked = fm.get("linked_experiments", [])
        if not linked:
            print(
                json.dumps(
                    {
                        "status": "error",
                        "message": "linked_experiments must be non-empty "
                        "to transition to in_progress",
                    }
                )
            )
            sys.exit(1)

    if entity_type == "ideas" and new_status == "failed":
        if not reason:
            print(
                json.dumps(
                    {
                        "status": "error",
                        "message": "--reason is required to transition to failed",
                    }
                )
            )
            sys.exit(1)

    if entity_type == "experiments" and new_status == "completed":
        if not fm.get("key_result"):
            print(
                json.dumps(
                    {
                        "status": "error",
                        "message": "key_result must be non-empty "
                        "to transition to completed",
                    }
                )
            )
            sys.exit(1)

    if entity_type == "claims" and new_status == "supported":
        evidence = fm.get("evidence", [])
        has_strong = any(
            isinstance(e, dict) and e.get("strength") == "strong"
            for e in (evidence if isinstance(evidence, list) else [])
        )
        if not has_strong:
            print(
                json.dumps(
                    {
                        "status": "error",
                        "message": "Must have at least one 'strong' evidence "
                        "to transition to supported",
                    }
                )
            )
            sys.exit(1)

    # Apply transition
    content = p.read_text(encoding="utf-8")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    content, _, _ = _update_frontmatter_field(content, "status", new_status)

    # Auto-set related fields
    auto_set: list[str] = []
    auto_key = (entity_type, new_status)
    if auto_key in AUTO_FIELDS:
        for field, val in AUTO_FIELDS[auto_key].items():
            actual_val = today if val == "_today_" else val
            try:
                content, _, _ = _update_frontmatter_field(content, field, actual_val)
                auto_set.append(field)
            except ValueError:
                pass  # Field doesn't exist, skip

    # Set failure_reason if transitioning idea to failed
    if entity_type == "ideas" and new_status == "failed" and reason:
        try:
            content, _, _ = _update_frontmatter_field(content, "failure_reason", reason)
            auto_set.append("failure_reason")
        except ValueError:
            pass

    # Atomic write
    tmp = p.with_suffix(".tmp")
    try:
        tmp.write_text(content, encoding="utf-8")
        tmp.rename(p)
    finally:
        if tmp.exists():
            tmp.unlink()

    result: dict = {
        "status": "ok",
        "entity": f"{entity_type}/{p.stem}",
        "old_status": current_status,
        "new_status": new_status,
    }
    if auto_set:
        result["auto_set"] = auto_set
    print(json.dumps(result, ensure_ascii=False))


# ---------------------------------------------------------------------------
# Batch edge creation
# ---------------------------------------------------------------------------


def batch_edges(wiki_root: str) -> None:
    """Create multiple edges from a JSON array on stdin."""
    try:
        data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as e:
        print(json.dumps({"status": "error", "message": f"Invalid JSON: {e}"}))
        sys.exit(1)

    if not isinstance(data, list):
        print(json.dumps({"status": "error", "message": "Expected JSON array"}))
        sys.exit(1)

    edges_path = Path(wiki_root) / DERIVED_DIR / "edges.jsonl"
    edges_path.parent.mkdir(parents=True, exist_ok=True)

    # Load existing edges for dedup
    existing: set[tuple[str, str, str]] = set()
    if edges_path.exists():
        for line in edges_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
                existing.add(_edge_key(e))
            except json.JSONDecodeError:
                continue

    added = 0
    existed = 0
    warnings: list[str] = []
    errors: list[str] = []
    root = Path(wiki_root)

    new_lines: list[str] = []
    for index, item in enumerate(data, start=1):
        from_id = item.get("from", "")
        to_id = item.get("to", "")
        edge_type = item.get("type", "")
        evidence = item.get("evidence", "")
        confidence = item.get("confidence", "")
        symmetric = _truthy(item.get("symmetric", False))
        item_label = f"item {index} ({from_id} -> {to_id}, type={edge_type})"

        if edge_type not in VALID_EDGE_TYPES:
            errors.append(f"{item_label}: unknown edge type '{edge_type}'")
            continue
        if confidence and confidence not in EDGE_CONFIDENCE_VALUES:
            errors.append(f"{item_label}: unknown confidence '{confidence}'")
            continue

        from_id, to_id, is_symmetric, error = _canonical_edge_ids(
            from_id, to_id, edge_type, symmetric
        )
        if error:
            errors.append(f"{item_label}: {error}")
            continue
        item_errors = _semantic_edge_errors(
            edge_type, from_id, to_id, confidence, evidence
        )
        if item_errors:
            errors.extend(f"{item_label}: {msg}" for msg in item_errors)
            continue

        triple = _edge_key(
            {
                "from": from_id,
                "to": to_id,
                "type": edge_type,
                "symmetric": is_symmetric,
            }
        )
        if triple in existing:
            existed += 1
            continue

        # Entity validation
        warnings.extend(_validate_node_refs(root, from_id, to_id))
        warnings.extend(
            _semantic_edge_warnings(edge_type, from_id, to_id, confidence, evidence)
        )

        edge = {
            "from": from_id,
            "to": to_id,
            "type": edge_type,
            "evidence": evidence,
            "date": _today(),
        }
        if confidence:
            edge["confidence"] = confidence
        if is_symmetric:
            edge["symmetric"] = True
        new_lines.append(json.dumps(edge, ensure_ascii=False))
        existing.add(triple)
        added += 1

    if errors:
        print(
            json.dumps(
                {
                    "status": "error",
                    "added": 0,
                    "existed": existed,
                    "errors": errors,
                    "warnings": warnings,
                },
                ensure_ascii=False,
            )
        )
        sys.exit(1)

    if new_lines:
        with open(edges_path, "a", encoding="utf-8") as f:
            for line in new_lines:
                f.write(line + "\n")

    print(
        json.dumps(
            {"status": "ok", "added": added, "existed": existed, "warnings": warnings},
            ensure_ascii=False,
        )
    )


# ---------------------------------------------------------------------------
# Rebuild index.md
# ---------------------------------------------------------------------------


def rebuild_index(wiki_root: str) -> None:
    """Regenerate a valid YAML catalog across knowledge and independent roots."""
    root = Path(wiki_root)
    catalog: dict[str, list[dict] | None] = {}
    counts: dict[str, int] = {}
    fields = ("title", "tags", "status", "importance", "research_modes",
              "research_object_tags", "confidence", "domain", "target_claim",
              "priority", "affiliation", "maturity")
    for entity_type in [*ENTITY_DIRS, "outputs"]:
        directory = content_directory(root, entity_type)
        entries = []
        for page in markdown_pages(directory):
            metadata = _parse_frontmatter(page)
            entry = {"slug": page.stem}
            if entity_type in {"experiments", "outputs"}:
                entry["path"] = os.path.relpath(page, root).replace(os.sep, "/")
            for field in fields:
                if field in metadata:
                    if field in {"tags", "research_modes", "research_object_tags"} and not metadata[field]:
                        continue
                    entry[field] = metadata[field]
            entries.append(entry)
        catalog[entity_type] = entries or None
        counts[entity_type] = len(entries)

    content = "# Wiki Index\n\n" + yaml.safe_dump(catalog, allow_unicode=True, sort_keys=False)
    (root / "index.md").write_text(content, encoding="utf-8")
    print(json.dumps({"status": "ok", "entities": counts}, ensure_ascii=False))


# ---------------------------------------------------------------------------
# Topic backfill
# ---------------------------------------------------------------------------


def topic_backfill(wiki_root: str) -> None:
    """Append matching papers to each topic's seminal_works / SOTA tracker.

    Backfills topic placement for existing papers using their tags and
    importance. Normal /ingest runs place papers during Phase E; this helper
    repairs missing placements when requested.

    Matching rule (matches /ingest Part B):
      - paper.tags ∩ topic.tags must be non-empty (or paper.domain in topic.tags)
      - importance >= 4 → append `- [[paper-slug]]` to ## Seminal works
      - importance < 4  → append `- [[paper-slug]]` to ## SOTA tracker
      - existing entries are detected and skipped (idempotent)

    NOT handled here (deferred to a later /ingest or /edit pass):
      - topic.key_people backfill (requires "is the author a key figure"
        judgment, which is fuzzy and not safe to automate)
      - topic.tags inference (topics that have no tags get no matches)

    Idempotent: re-running on a wiki that's already backfilled is a no-op.
    """
    root = Path(wiki_root)
    topics_dir = root / "topics"
    papers_dir = root / "papers"

    if not topics_dir.exists() or not papers_dir.exists():
        print(
            json.dumps(
                {
                    "status": "ok",
                    "topics_scanned": 0,
                    "topics_matched": 0,
                    "lines_added": 0,
                    "lines_skipped_existing": 0,
                    "per_topic": {},
                    "note": "topics/ or papers/ missing",
                }
            )
        )
        return

    def _as_str_set(val) -> set[str]:
        if not val:
            return set()
        if isinstance(val, str):
            return {val.strip().lower()} if val.strip() else set()
        if isinstance(val, list):
            return {str(t).strip().lower() for t in val if str(t).strip()}
        return set()

    # Pre-load all paper frontmatter once
    papers: list[dict] = []
    for p in sorted(markdown_pages(papers_dir)):
        fm = _parse_frontmatter(p)
        slug = p.stem
        tags = _as_str_set(fm.get("tags"))
        domain = str(fm.get("domain", "")).strip().lower()
        if domain:
            tags.add(domain)
        try:
            importance = int(str(fm.get("importance", "3")).strip())
        except (TypeError, ValueError):
            importance = 3
        papers.append({"slug": slug, "tags": tags, "importance": importance})

    added = 0
    skipped_existing = 0
    matched_topics = 0
    per_topic: dict[str, dict[str, int]] = {}

    for tpath in sorted(markdown_pages(topics_dir)):
        topic_slug = tpath.stem
        tfm = _parse_frontmatter(tpath)
        ttags = _as_str_set(tfm.get("tags"))
        if not ttags:
            per_topic[topic_slug] = {
                "added": 0,
                "skipped": 0,
                "note": "topic has no tags",
            }
            continue

        seminal: list[str] = []
        sota: list[str] = []
        for paper in papers:
            if not (ttags & paper["tags"]):
                continue
            link = f"- [[{paper['slug']}]]"
            if paper["importance"] >= 4:
                seminal.append(link)
            else:
                sota.append(link)

        if not seminal and not sota:
            per_topic[topic_slug] = {"added": 0, "skipped": 0}
            continue

        matched_topics += 1
        t_added, t_skipped = 0, 0
        if seminal:
            a, s = _append_lines_to_section(tpath, "## Seminal works", seminal)
            t_added += a
            t_skipped += s
        if sota:
            a, s = _append_lines_to_section(tpath, "## SOTA tracker", sota)
            t_added += a
            t_skipped += s

        added += t_added
        skipped_existing += t_skipped
        per_topic[topic_slug] = {"added": t_added, "skipped": t_skipped}

    print(
        json.dumps(
            {
                "status": "ok",
                "topics_scanned": len(per_topic),
                "topics_matched": matched_topics,
                "lines_added": added,
                "lines_skipped_existing": skipped_existing,
                "per_topic": per_topic,
            },
            ensure_ascii=False,
        )
    )


def _find_section_heading(content: str, heading: str) -> int:
    """Locate an exact markdown heading in `content`.

    Returns the offset of the leading newline of the matched heading line, or
    -1 if not found. The match must be exact: the character following
    `heading` has to be `\\n`, `\\r`, or end-of-string. This rejects prefix
    collisions like `## Seminal works (extended)` matching `## Seminal works`,
    which would otherwise let the caller insert text inside another heading.
    """
    needle = f"\n{heading}"
    start = 0
    while True:
        idx = content.find(needle, start)
        if idx == -1:
            return -1
        end_of_match = idx + len(needle)
        if end_of_match == len(content) or content[end_of_match] in "\n\r":
            return idx
        start = idx + 1


def _append_lines_to_section(
    fpath: Path, heading: str, lines: list[str]
) -> tuple[int, int]:
    """Append lines under a markdown heading. Returns (added, skipped).

    - Idempotent: re-appending an already-present line in the same section
      returns it as `skipped`, not `added`.
    - Dedup is **section-scoped** in both branches (existing section AND
      newly-created section). The previous version dedup'd the
      missing-section path against the entire file, which silently dropped
      lines that happened to appear in unrelated prose like ## Overview.
    - Heading match is exact (see `_find_section_heading`) to prevent
      `## Seminal works (extended)` collisions corrupting the file.
    - Inserts new lines immediately after the heading (and any blank lines
      that follow it), before existing content.
    """
    content = fpath.read_text(encoding="utf-8")
    section_start = _find_section_heading(content, heading)

    if section_start == -1:
        # Section missing — create it at EOF. The new section starts empty,
        # so dedup is unnecessary; just append all requested lines.
        body = "\n".join(lines)
        content = content.rstrip() + f"\n\n{heading}\n\n{body}\n"
        fpath.write_text(content, encoding="utf-8")
        return (len(lines), 0)

    # Slice that belongs to this section (up to next ## heading or EOF).
    body_start = section_start + 1 + len(heading)
    rest = content[body_start:]
    next_section = re.search(r"\n## ", rest)
    section_end = body_start + (next_section.start() if next_section else len(rest))
    section_text = content[body_start:section_end]

    new_lines = [line for line in lines if line.strip() not in section_text]
    skipped = len(lines) - len(new_lines)
    if not new_lines:
        return (0, skipped)

    # Insert immediately after the heading line + any blank lines following it.
    insert_pos = body_start
    while insert_pos < section_end and content[insert_pos] == "\n":
        insert_pos += 1

    insertion = "\n".join(new_lines) + "\n"
    new_content = content[:insert_pos] + insertion + content[insert_pos:]
    fpath.write_text(new_content, encoding="utf-8")
    return (len(new_lines), skipped)


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------


def _log_period_filename(now: datetime) -> str:
    """Return the weekly log filename as yyyy-mm-wN.md.

    `wN` is the week-of-month bucket: days 1-7 are w1, 8-14 are w2,
    and so on.
    """
    week_of_month = ((now.day - 1) // 7) + 1
    return f"{now:%Y-%m}-w{week_of_month}.md"


def _parse_log_message(message: str) -> tuple[str, str]:
    """Split `skill | details` log messages into a section name and entry text."""
    if "|" in message:
        skill_part, details = message.split("|", 1)
    else:
        skill_part, details = "general", message

    skill_tokens = skill_part.strip().lstrip("/").split()
    skill = (skill_tokens or ["general"])[0]
    skill_args = " ".join(skill_tokens[1:])
    details = re.sub(r"\s+", " ", details.strip()) or "(no details)"
    if skill_args:
        details = f"{skill_args} | {details}"
    return skill, details


def _append_log_section_line(log_path: Path, skill: str, line: str) -> None:
    """Append a log line under a skill heading in a weekly log file."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    heading = f"## {skill}"
    if log_path.exists():
        content = log_path.read_text(encoding="utf-8")
        if not content.strip():
            content = LOG_HEADER
    else:
        content = LOG_HEADER

    if not content.startswith("# "):
        content = LOG_HEADER + content.lstrip()

    heading_re = re.compile(rf"(?m)^##\s+{re.escape(skill)}\s*$")
    match = heading_re.search(content)
    if not match:
        new_content = content.rstrip() + f"\n\n{heading}\n{line}\n"
        log_path.write_text(new_content, encoding="utf-8")
        return

    body_start = match.end()
    next_heading = re.search(r"(?m)^##\s+", content[body_start:])
    section_end = body_start + (
        next_heading.start() if next_heading else len(content[body_start:])
    )
    before = content[:section_end].rstrip()
    after = content[section_end:].lstrip("\n")
    if after:
        new_content = f"{before}\n{line}\n\n{after}"
    else:
        new_content = f"{before}\n{line}\n"
    log_path.write_text(new_content, encoding="utf-8")


def append_log(wiki_root: str, message: str) -> None:
    """Append a timestamped entry to the current weekly log file.

    Format:
      log/yyyy-mm-wN.md
      ## skill
      [YYYY-MM-DD] action | details
    """
    now = datetime.now().astimezone()
    date_str = now.strftime("%Y-%m-%d")
    skill, details = _parse_log_message(message)
    log_path = Path(wiki_root) / LOG_DIR / _log_period_filename(now)
    _append_log_section_line(log_path, skill, f"[{date_str}] {details}")


# ---------------------------------------------------------------------------
# Frontmatter engine (parse / serialize / update)
# ---------------------------------------------------------------------------


def _parse_scalar(val: str):
    """Parse a YAML scalar value to Python type."""
    if not val:
        return ""
    # Strip quotes
    if len(val) >= 2 and val[0] in ('"', "'") and val[-1] == val[0]:
        return val[1:-1]
    # Inline list: [a, b, c]
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1]
        if not inner.strip():
            return []
        return [x.strip().strip('"').strip("'") for x in inner.split(",") if x.strip()]
    # Boolean
    if val.lower() in ("true", "yes"):
        return True
    if val.lower() in ("false", "no"):
        return False
    # Float (must check before int — "0.5" has digits but also a dot)
    if re.match(r"^-?\d+\.\d+$", val):
        return float(val)
    # Integer
    if re.match(r"^-?\d+$", val):
        return int(val)
    return val


def _parse_frontmatter(path: Path) -> dict:
    """Extract YAML frontmatter as a dict."""
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}

    m = FRONTMATTER_RE.match(content)
    if not m:
        return {}

    try:
        return dict(frontmatter.loads(content).metadata)
    except Exception:
        return _parse_yaml_block(m.group(1))


def _parse_yaml_block(text: str) -> dict:
    """Parse a block of YAML text into a dict."""
    try:
        loaded = yaml.safe_load(text) or {}
        return loaded if isinstance(loaded, dict) else {}
    except yaml.YAMLError:
        pass

    fm: dict = {}
    lines = text.split("\n")
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Skip empty lines and comments
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        # Must be a top-level key: value
        if ":" not in stripped:
            i += 1
            continue

        # Only process lines that start at column 0 (top-level keys)
        if line[0] == " ":
            i += 1
            continue

        key, _, val = stripped.partition(":")
        key = key.strip()
        val = val.strip()

        if val:
            # Inline value
            fm[key] = _parse_scalar(val)
            i += 1
        else:
            # Block value: peek at subsequent indented lines
            block_lines: list[str] = []
            i += 1
            while i < len(lines):
                next_line = lines[i]
                # Stop at non-indented line (next top-level key or ---)
                if next_line and not next_line[0].isspace():
                    break
                block_lines.append(next_line)
                i += 1

            fm[key] = _parse_block_value(block_lines)

    return fm


def _parse_block_value(lines: list[str]) -> list | dict | str:
    """Parse indented lines that follow a key with no inline value.

    Returns a list (if lines start with ``- ``), a dict (if lines are
    ``key: value``), or an empty string if no content.
    """
    # Filter to non-empty lines
    content_lines = [line for line in lines if line.strip()]
    if not content_lines:
        return ""

    first = content_lines[0].strip()

    # Block list (starts with "- ")
    if first.startswith("- "):
        return _parse_block_list(lines)

    # Nested dict (indented key: value pairs)
    if ":" in first:
        result: dict = {}
        for line in content_lines:
            s = line.strip()
            if ":" in s:
                k, _, v = s.partition(":")
                result[k.strip()] = _parse_scalar(v.strip())
        return result

    return ""


def _parse_block_list(lines: list[str]) -> list:
    """Parse a YAML block list, handling both simple items and list-of-dicts."""
    items: list = []
    current_dict: dict | None = None

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith("- "):
            # New list item — flush previous dict if any
            if current_dict is not None:
                items.append(current_dict)
                current_dict = None

            item_content = stripped[2:].strip()

            if ":" in item_content:
                # Dict item start: "- source: paper-slug"
                current_dict = {}
                k, _, v = item_content.partition(":")
                current_dict[k.strip()] = _parse_scalar(v.strip())
            else:
                # Simple item: "- value"
                items.append(_parse_scalar(item_content))

        elif current_dict is not None and ":" in stripped:
            # Continuation of a dict item (indented key: value)
            k, _, v = stripped.partition(":")
            current_dict[k.strip()] = _parse_scalar(v.strip())

    # Flush last dict
    if current_dict is not None:
        items.append(current_dict)

    return items


def _serialize_frontmatter(fm: dict) -> str:
    """Serialize a dict back to YAML frontmatter string (between --- markers).

    Handles scalars, inline lists, block lists-of-dicts, and nested dicts.
    """
    try:
        return yaml.safe_dump(
            fm,
            allow_unicode=True,
            default_flow_style=False,
            sort_keys=False,
        )
    except yaml.YAMLError:
        pass

    lines: list[str] = []

    for key, val in fm.items():
        if val is None or val == "":
            lines.append(f'{key}: ""')
        elif isinstance(val, bool):
            lines.append(f"{key}: {'true' if val else 'false'}")
        elif isinstance(val, (int, float)):
            lines.append(f"{key}: {val}")
        elif isinstance(val, str):
            # Quote strings that contain special chars
            if any(c in val for c in ":#{}[]&*!|>',\""):
                lines.append(f'{key}: "{val}"')
            else:
                lines.append(f"{key}: {val}")
        elif isinstance(val, list):
            if not val:
                lines.append(f"{key}: []")
            elif all(isinstance(x, (str, int, float, bool)) for x in val):
                # Short inline list for simple items
                formatted = ", ".join(
                    f'"{x}"'
                    if isinstance(x, str) and any(c in x for c in ":#,[]")
                    else str(x)
                    for x in val
                )
                lines.append(f"{key}: [{formatted}]")
            else:
                # List of dicts — block form
                lines.append(f"{key}:")
                for item in val:
                    if isinstance(item, dict):
                        first = True
                        for dk, dv in item.items():
                            prefix = "  - " if first else "    "
                            first = False
                            if isinstance(dv, str) and any(c in dv for c in ":#{}[]"):
                                lines.append(f'{prefix}{dk}: "{dv}"')
                            else:
                                lines.append(f"{prefix}{dk}: {dv}")
                    else:
                        lines.append(f"  - {item}")
        elif isinstance(val, dict):
            lines.append(f"{key}:")
            for dk, dv in val.items():
                if isinstance(dv, str) and any(c in dv for c in ":#{}[]"):
                    lines.append(f'  {dk}: "{dv}"')
                else:
                    lines.append(f"  {dk}: {dv}")

    return "\n".join(lines) + "\n"


def _update_frontmatter_field(
    content: str, field: str, value, append: bool = False
) -> tuple[str, str, str]:
    """Update a single field in a file's frontmatter text.

    Returns ``(new_content, old_value_str, new_value_str)``.
    Raises ``ValueError`` if frontmatter or field not found.
    """
    m = FRONTMATTER_RE.match(content)
    if not m:
        raise ValueError("No frontmatter found")

    fm_text = m.group(1)
    after_fm = content[m.end() :]

    # Parse existing frontmatter
    fm = _parse_yaml_block(fm_text)

    if field not in fm and not append:
        raise ValueError(f"Field '{field}' not found in frontmatter")

    old_val = fm.get(field, "")
    old_str = (
        json.dumps(old_val, ensure_ascii=False)
        if not isinstance(old_val, str)
        else old_val
    )

    if append:
        # Append to list field
        existing = fm.get(field, [])
        if isinstance(existing, list):
            if value not in existing:
                existing.append(value)
        elif isinstance(existing, str) and existing:
            existing = [existing, value]
        else:
            existing = [value]
        fm[field] = existing
    else:
        fm[field] = value

    new_val = fm[field]
    new_str = (
        json.dumps(new_val, ensure_ascii=False)
        if not isinstance(new_val, str)
        else new_val
    )

    # Rebuild file
    new_fm_text = _serialize_frontmatter(fm)
    new_content = f"---\n{new_fm_text}---{after_fm}"

    return new_content, old_str, new_str


# ---------------------------------------------------------------------------
# Frontmatter CLI commands
# ---------------------------------------------------------------------------


def read_meta(path: str, field: str | None = None) -> None:
    """Read frontmatter from a wiki page, output as JSON."""
    p = Path(path)
    if not p.exists():
        print(json.dumps({"status": "error", "message": f"File not found: {path}"}))
        sys.exit(1)

    fm = _parse_frontmatter(p)
    if not fm:
        print(json.dumps({"status": "error", "message": "No frontmatter found"}))
        sys.exit(1)

    if field is None:
        print(_json_dumps(fm, ensure_ascii=False, indent=2))
    else:
        if field not in fm:
            print(
                json.dumps(
                    {
                        "status": "error",
                        "message": f"Field '{field}' not in frontmatter",
                    }
                )
            )
            sys.exit(1)
        val = fm[field]
        print(_json_dumps(val, ensure_ascii=False))


def set_meta(path: str, field: str, value: str, append: bool = False) -> None:
    """Set a frontmatter field value in a wiki page."""
    p = Path(path)
    if not p.exists():
        print(json.dumps({"status": "error", "message": f"File not found: {path}"}))
        sys.exit(1)

    content = p.read_text(encoding="utf-8")

    # Parse the value string into appropriate Python type
    parsed_value = _parse_scalar(value)

    try:
        if append:
            # For append, value is always treated as a string to add to a list
            new_content, old_str, new_str = _update_frontmatter_field(
                content, field, value, append=True
            )
        else:
            new_content, old_str, new_str = _update_frontmatter_field(
                content, field, parsed_value, append=False
            )
    except ValueError as e:
        print(json.dumps({"status": "error", "message": str(e)}))
        sys.exit(1)

    # Atomic write via temp file + rename
    tmp = p.with_suffix(".tmp")
    try:
        tmp.write_text(new_content, encoding="utf-8")
        tmp.rename(p)
    finally:
        if tmp.exists():
            tmp.unlink()

    result = {"status": "ok", "field": field, "old": old_str, "new": new_str}
    if append:
        result["action"] = "append"
    print(json.dumps(result, ensure_ascii=False))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
# Checkpoint management (for resumable batch operations)
# ---------------------------------------------------------------------------


def _checkpoint_path(wiki_root: str, task_id: str) -> Path:
    return Path(wiki_root) / ".checkpoints" / f"{task_id}.json"


def _checkpoint_read(wiki_root: str, task_id: str, strict: bool = False) -> dict:
    """Load a checkpoint file and normalize it to the current schema.

    Backward-compat: old checkpoints written before the `metadata` field existed
    load cleanly — the missing key is filled with an empty dict on next write.

    strict=False (default, used by writers like checkpoint_save / checkpoint_set_meta):
        Corrupt files are silently treated as empty so the next write repairs them.
        A non-dict top-level JSON (e.g. `[]` or `"null"`) is also ignored.
    strict=True (used by checkpoint_load):
        Re-raises json.JSONDecodeError and raises ValueError on non-dict top-level JSON.
        Lets checkpoint_load surface an explicit corruption report to the caller.
    """
    cp_file = _checkpoint_path(wiki_root, task_id)
    data = {"task_id": task_id, "completed": [], "failed": [], "metadata": {}}
    _PARSE_FAILED = object()  # sentinel: distinguishes parse-failed from parsed-to-None
    if cp_file.exists():
        try:
            loaded = json.loads(cp_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            if strict:
                raise
            loaded = _PARSE_FAILED
        if isinstance(loaded, dict):
            data.update(loaded)
        elif loaded is not _PARSE_FAILED and strict:
            # loaded parsed successfully but is not a dict (e.g. null, [], "str", 42)
            raise ValueError("checkpoint top-level JSON is not an object")
    data.setdefault("completed", [])
    data.setdefault("failed", [])
    data.setdefault("metadata", {})
    if not isinstance(data["metadata"], dict):
        data["metadata"] = {}
    return data


def _checkpoint_write(wiki_root: str, task_id: str, data: dict) -> None:
    cp_dir = Path(wiki_root) / ".checkpoints"
    cp_dir.mkdir(parents=True, exist_ok=True)
    cp_file = cp_dir / f"{task_id}.json"
    cp_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def checkpoint_save(
    wiki_root: str, task_id: str, item: str, status: str = "completed"
) -> None:
    """Record an item as completed/failed in a checkpoint file."""
    data = _checkpoint_read(wiki_root, task_id)

    target_list = "completed" if status == "completed" else "failed"
    if item not in data[target_list]:
        data[target_list].append(item)

    _checkpoint_write(wiki_root, task_id, data)
    print(
        json.dumps(
            {"status": "ok", "task_id": task_id, "item": item, "item_status": status}
        )
    )


def checkpoint_set_meta(wiki_root: str, task_id: str, key: str, value: str) -> None:
    """Persist a key/value pair in the checkpoint's metadata dict.

    Creates the checkpoint file if it does not exist. Preserves the existing
    completed/failed lists. Designed for small pieces of cross-step state
    like the `/init` stash ref that must survive an interrupted run.
    """
    data = _checkpoint_read(wiki_root, task_id)
    data["metadata"][key] = value
    _checkpoint_write(wiki_root, task_id, data)
    print(json.dumps({"status": "ok", "task_id": task_id, "key": key, "value": value}))


def checkpoint_get_meta(wiki_root: str, task_id: str, key: str = "") -> None:
    """Read a metadata value (by key) or the whole metadata dict (if key is empty).

    - With a key: prints the raw value (empty string if missing). Exit code 0 either way.
    - Without a key: prints the metadata dict as JSON.
    Useful for bash capture via `$(...)` — a missing key prints nothing, so
    callers can safely `[ -n "$x" ]` to check.
    """
    data = _checkpoint_read(wiki_root, task_id)
    meta = data.get("metadata", {})
    if key:
        value = meta.get(key, "")
        # Print a raw value (no JSON wrapping) so shell capture is clean.
        print(value)
    else:
        print(_json_dumps(meta, ensure_ascii=False))


def checkpoint_load(wiki_root: str, task_id: str) -> None:
    """Load checkpoint state for a task. Returns JSON with completed/failed/metadata.

    A missing file reports `exists: false` with empty lists/dict.
    A corrupt or non-dict file reports `exists: false` with `error: "corrupt checkpoint"`
    — the writers (checkpoint_save / checkpoint_set_meta) will silently repair it on
    the next write, but the read path surfaces the corruption so tooling can flag it.
    """
    cp_file = _checkpoint_path(wiki_root, task_id)

    if not cp_file.exists():
        print(
            json.dumps(
                {
                    "task_id": task_id,
                    "completed": [],
                    "failed": [],
                    "metadata": {},
                    "exists": False,
                }
            )
        )
        return

    try:
        data = _checkpoint_read(wiki_root, task_id, strict=True)
    except (json.JSONDecodeError, ValueError):
        print(
            json.dumps(
                {
                    "task_id": task_id,
                    "completed": [],
                    "failed": [],
                    "metadata": {},
                    "exists": False,
                    "error": "corrupt checkpoint",
                }
            )
        )
        return

    data["exists"] = True
    print(_json_dumps(data))


def checkpoint_clear(wiki_root: str, task_id: str) -> None:
    """Remove a checkpoint file."""
    root = Path(wiki_root)
    cp_file = root / ".checkpoints" / f"{task_id}.json"
    if cp_file.exists():
        cp_file.unlink()
    print(json.dumps({"status": "ok", "task_id": task_id, "cleared": True}))


# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command")

    # init
    p = sub.add_parser("init", help="Initialize wiki directory structure")
    p.add_argument("wiki_root", help="Path to wiki/ directory")

    # slug
    p = sub.add_parser("slug", help="Generate kebab-case slug from title")
    p.add_argument("title", help="Paper or concept title")

    # paper-slug
    p = sub.add_parser(
        "paper-slug", help="Generate citation-key style slug for a paper page"
    )
    p.add_argument("title", help="Paper title")
    p.add_argument(
        "--citation-key", default="", help="Zotero/Better BibTeX citation key"
    )
    p.add_argument(
        "--authors", default="", help="Author string; first author is used for fallback"
    )
    p.add_argument("--year", default="", help="Publication year; used for fallback")
    p.add_argument(
        "--bibtex",
        default="",
        help="BibTeX entry; citekey/author/title/year are used when provided",
    )

    # add-edge
    p = sub.add_parser("add-edge", help="Add typed edge to graph")
    p.add_argument("wiki_root", nargs="?", default="")
    p.add_argument("--from", dest="from_id", default="")
    p.add_argument("--to", dest="to_id", default="")
    p.add_argument("--type", dest="edge_type", default="")
    p.add_argument("--evidence", default="")
    p.add_argument(
        "--confidence", default="", choices=["", *sorted(EDGE_CONFIDENCE_VALUES)]
    )
    p.add_argument("--symmetric", action="store_true")

    # add-citation
    p = sub.add_parser(
        "add-citation", help="Add paper citation to graph/citations.jsonl"
    )
    p.add_argument("wiki_root")
    p.add_argument("--from", dest="from_id", required=True)
    p.add_argument("--to", dest="to_id", required=True)
    p.add_argument(
        "--source", default="literature_api", choices=sorted(CITATION_SOURCES)
    )

    # rebuild-context-brief
    p = sub.add_parser("rebuild-context-brief", help="Regenerate context_brief.md")
    p.add_argument("wiki_root")
    p.add_argument("--max-chars", type=int, default=8000)

    # rebuild-open-questions
    p = sub.add_parser("rebuild-open-questions", help="Regenerate open_questions.md")
    p.add_argument("wiki_root")

    # stats
    p = sub.add_parser("stats", help="Print wiki statistics")
    p.add_argument("wiki_root")
    p.add_argument("--json", action="store_true")

    # maturity
    p = sub.add_parser("maturity", help="Assess wiki maturity level (cold/warm/hot)")
    p.add_argument("wiki_root")
    p.add_argument("--json", action="store_true")

    # log
    p = sub.add_parser("log", help="Append audit log entry")
    p.add_argument("wiki_root")
    p.add_argument("message")

    # read-meta
    p = sub.add_parser("read-meta", help="Read frontmatter field(s) as JSON")
    p.add_argument("path", help="Path to .md file")
    p.add_argument(
        "field", nargs="?", default=None, help="Specific field (omit for all)"
    )

    # set-meta
    p = sub.add_parser("set-meta", help="Set a frontmatter field")
    p.add_argument("path")
    p.add_argument("field")
    p.add_argument("value")
    p.add_argument(
        "--append",
        action="store_true",
        help="Append value to a list field instead of replacing",
    )

    # find
    p = sub.add_parser("find", help="Search entities by frontmatter fields")
    p.add_argument("wiki_root")
    p.add_argument("entity_type", choices=ENTITY_DIRS)

    # find-similar-concept
    p = sub.add_parser(
        "find-similar-concept",
        help="Detect existing concepts/foundations that semantically overlap with a candidate (call this BEFORE creating a new concept page)",
    )
    p.add_argument("wiki_root")
    p.add_argument("title", help="Candidate concept title")
    p.add_argument(
        "--aliases",
        default="",
        help="Comma-separated list of candidate aliases / alternative names",
    )

    # find-similar-claim
    p = sub.add_parser(
        "find-similar-claim",
        help="Detect existing claims that semantically overlap with a candidate (call this BEFORE creating a new claim page)",
    )
    p.add_argument("wiki_root")
    p.add_argument("title", help="Candidate claim title (the proposition itself)")
    p.add_argument(
        "--tags",
        default="",
        help="Comma-separated list of candidate tags (used as tiebreaker)",
    )

    # query
    p = sub.add_parser("query", help="Cross-entity knowledge queries")
    p.add_argument("wiki_root")
    p.add_argument(
        "subquery", choices=["weak-claims", "evidence-for", "ready-to-test", "orphans"]
    )
    p.add_argument("slug", nargs="?", help="Entity slug (for evidence-for)")
    p.add_argument("--threshold", type=float, default=0.5)

    # neighbors
    p = sub.add_parser("neighbors", help="Graph neighborhood traversal")
    p.add_argument("wiki_root")
    p.add_argument("node_id", help="Node ID (e.g. papers/lora)")
    p.add_argument("--depth", type=int, default=1)
    p.add_argument(
        "--edge-type", default=None, help="Comma-separated edge types to filter"
    )
    direction = p.add_mutually_exclusive_group()
    direction.add_argument("--incoming", action="store_true")
    direction.add_argument("--outgoing", action="store_true")

    # compile-context
    p = sub.add_parser("compile-context", help="Generate purpose-specific context")
    p.add_argument("wiki_root")
    p.add_argument(
        "--for", dest="purpose", required=True, choices=list(CONTEXT_BUDGETS.keys())
    )
    p.add_argument("--max-chars", type=int, default=8000)

    # transition
    p = sub.add_parser("transition", help="Transition entity lifecycle status")
    p.add_argument("path")
    p.add_argument("--to", dest="new_status", required=True)
    p.add_argument("--reason", default="")

    # batch-edges
    p = sub.add_parser("batch-edges", help="Create edges from stdin JSON array")
    p.add_argument("wiki_root")

    # dedup-edges
    p = sub.add_parser(
        "dedup-edges", help="Deduplicate edges.jsonl"
    )
    p.add_argument("wiki_root")

    # remove-edge
    p = sub.add_parser("remove-edge", help="Remove one edge guarded by its current evidence")
    p.add_argument("wiki_root")
    p.add_argument("--from", dest="from_id", required=True)
    p.add_argument("--to", dest="to_id", required=True)
    p.add_argument("--type", dest="edge_type", required=True)
    p.add_argument("--expected-evidence", required=True)

    # set-edge-confidence
    p = sub.add_parser(
        "set-edge-confidence", help="Set confidence on an existing graph edge"
    )
    p.add_argument("wiki_root")
    p.add_argument("--from", dest="from_id", required=True)
    p.add_argument("--to", dest="to_id", required=True)
    p.add_argument("--type", dest="edge_type", required=True)
    p.add_argument(
        "--confidence", required=True, choices=sorted(EDGE_CONFIDENCE_VALUES)
    )

    # set-edge-evidence
    p = sub.add_parser("set-edge-evidence", help="Replace evidence on one existing graph edge")
    p.add_argument("wiki_root")
    p.add_argument("--from", dest="from_id", required=True)
    p.add_argument("--to", dest="to_id", required=True)
    p.add_argument("--type", dest="edge_type", required=True)
    evidence_input = p.add_mutually_exclusive_group(required=True)
    evidence_input.add_argument("--evidence", help="Replacement evidence text")
    evidence_input.add_argument("--evidence-file", type=Path, help="UTF-8 file containing replacement evidence")
    p.add_argument("--expected-evidence", help="Reject the update if the current evidence differs")

    # dedup-citations
    p = sub.add_parser(
        "dedup-citations", help="Deduplicate citations.jsonl by paper pair"
    )
    p.add_argument("wiki_root")

    # prune-dangling-graph
    p = sub.add_parser(
        "prune-dangling-graph",
        help="Remove derived graph rows whose endpoints do not exist",
    )
    p.add_argument("wiki_root")

    p = sub.add_parser("remap-graph-nodes", help="Remap reviewed graph identities; reject conflicting metadata")
    p.add_argument("wiki_root")
    p.add_argument("--mapping", type=Path, required=True, help="JSON object mapping old node ids to canonical ids")

    # rebuild-index
    p = sub.add_parser("rebuild-index", help="Regenerate index.md from entity dirs")
    p.add_argument("wiki_root")

    # topic-backfill
    p = sub.add_parser(
        "topic-backfill",
        help="Append matching papers to topic seminal_works / SOTA tracker (post-merge sweep for /init)",
    )
    p.add_argument("wiki_root")

    # checkpoint-save
    p = sub.add_parser("checkpoint-save", help="Save item to batch checkpoint")
    p.add_argument("wiki_root")
    p.add_argument("task_id", help="Unique task identifier (e.g. init-2026-04-09)")
    p.add_argument("item", help="Item identifier (e.g. paper filename or slug)")
    p.add_argument(
        "--failed", action="store_true", help="Mark item as failed instead of completed"
    )

    # checkpoint-load
    p = sub.add_parser("checkpoint-load", help="Load batch checkpoint state")
    p.add_argument("wiki_root")
    p.add_argument("task_id")

    # checkpoint-clear
    p = sub.add_parser("checkpoint-clear", help="Remove a batch checkpoint")
    p.add_argument("wiki_root")
    p.add_argument("task_id")

    # checkpoint-set-meta
    p = sub.add_parser(
        "checkpoint-set-meta", help="Persist a key/value pair in checkpoint metadata"
    )
    p.add_argument("wiki_root")
    p.add_argument("task_id")
    p.add_argument("key")
    p.add_argument("value")

    # checkpoint-get-meta
    p = sub.add_parser(
        "checkpoint-get-meta",
        help="Read a metadata value (raw) or the whole metadata dict (JSON)",
    )
    p.add_argument("wiki_root")
    p.add_argument("task_id")
    p.add_argument(
        "key",
        nargs="?",
        default="",
        help="If given, print the raw value; otherwise print the whole metadata dict as JSON",
    )

    args, unknown_args = parser.parse_known_args()
    unknown_args = apply_legacy_add_edge_args(parser, args, unknown_args)
    if unknown_args and args.command != "find":
        parser.error(f"unrecognized arguments: {' '.join(unknown_args)}")

    runtime_paths = load_paths()
    configure_content_paths(runtime_paths)
    for attr in ("wiki_root", "path"):
        value = getattr(args, attr, None)
        if value and str(value).startswith("@"):
            setattr(args, attr, str(resolve_runtime_path(value, runtime_paths, role=attr, require_external=True)))
    if hasattr(args, "wiki_root") and args.wiki_root:
        args.wiki_root = _validate_cli_wiki_root(args.wiki_root)

    if args.command == "init":
        init_wiki(args.wiki_root)
    elif args.command == "slug":
        print(slugify(args.title))
    elif args.command == "paper-slug":
        print(
            paper_slugify(
                args.title,
                citation_key=args.citation_key,
                authors=args.authors,
                year=args.year,
                bibtex=args.bibtex,
            )
        )
    elif args.command == "add-edge":
        missing = []
        if not args.wiki_root:
            missing.append("wiki_root")
        if not args.from_id:
            missing.append("--from")
        if not args.to_id:
            missing.append("--to")
        if not args.edge_type:
            missing.append("--type")
        if missing:
            parser.error(
                "add-edge requires "
                f"{', '.join(missing)}. Use: add-edge '@configured' "
                '--from <id> --to <id> --type <type> --evidence "<text>"'
            )
        add_edge(
            args.wiki_root,
            args.from_id,
            args.to_id,
            args.edge_type,
            args.evidence,
            args.confidence,
            args.symmetric,
        )
    elif args.command == "add-citation":
        add_citation(args.wiki_root, args.from_id, args.to_id, args.source)
    elif args.command == "rebuild-context-brief":
        rebuild_context_brief(args.wiki_root, args.max_chars)
    elif args.command == "rebuild-open-questions":
        rebuild_open_questions(args.wiki_root)
    elif args.command == "stats":
        get_stats(args.wiki_root, as_json=args.json)
    elif args.command == "maturity":
        get_maturity(args.wiki_root, as_json=args.json)
    elif args.command == "log":
        append_log(args.wiki_root, args.message)
    elif args.command == "read-meta":
        read_meta(args.path, args.field)
    elif args.command == "set-meta":
        set_meta(args.path, args.field, args.value, args.append)
    elif args.command == "find":
        # Parse remaining args as --field value pairs
        filters: list[tuple[str, str]] = []
        remaining = unknown_args
        it = iter(remaining)
        for arg in it:
            if arg.startswith("--"):
                field_name = arg[2:]
                try:
                    val = next(it)
                except StopIteration:
                    break
                filters.append((field_name, val))
        find_entities(args.wiki_root, args.entity_type, filters)
    elif args.command == "find-similar-concept":
        aliases = [a.strip() for a in args.aliases.split(",") if a.strip()]
        find_similar_concept(args.wiki_root, args.title, aliases)
    elif args.command == "find-similar-claim":
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]
        find_similar_claim(args.wiki_root, args.title, tags)
    elif args.command == "query":
        if args.subquery == "weak-claims":
            query_weak_claims(args.wiki_root, args.threshold)
        elif args.subquery == "evidence-for":
            if not args.slug:
                print(
                    json.dumps(
                        {
                            "status": "error",
                            "message": "evidence-for requires a claim slug",
                        }
                    )
                )
                sys.exit(1)
            query_evidence_for(args.wiki_root, args.slug)
        elif args.subquery == "ready-to-test":
            query_ready_to_test(args.wiki_root)
        elif args.subquery == "orphans":
            query_orphans(args.wiki_root)
    elif args.command == "neighbors":
        edge_type_list = args.edge_type.split(",") if args.edge_type else None
        direction = (
            "incoming" if args.incoming else "outgoing" if args.outgoing else "both"
        )
        neighbors(args.wiki_root, args.node_id, args.depth, edge_type_list, direction)
    elif args.command == "compile-context":
        compile_context(args.wiki_root, args.purpose, args.max_chars)
    elif args.command == "transition":
        transition(args.path, args.new_status, args.reason)
    elif args.command == "batch-edges":
        batch_edges(args.wiki_root)
    elif args.command == "remove-edge":
        remove_edge(args.wiki_root, args.from_id, args.to_id, args.edge_type, args.expected_evidence)
    elif args.command == "dedup-edges":
        dedup_edges(args.wiki_root)
    elif args.command == "set-edge-confidence":
        set_edge_confidence(
            args.wiki_root, args.from_id, args.to_id, args.edge_type, args.confidence
        )
    elif args.command == "set-edge-evidence":
        evidence = args.evidence
        if args.evidence_file is not None:
            try:
                evidence = args.evidence_file.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                parser.error(f"Cannot read --evidence-file: {exc}")
        set_edge_evidence(args.wiki_root, args.from_id, args.to_id,
                          args.edge_type, evidence, args.expected_evidence)
    elif args.command == "dedup-citations":
        dedup_citations(args.wiki_root)
    elif args.command == "prune-dangling-graph":
        prune_dangling_graph(args.wiki_root)
    elif args.command == "remap-graph-nodes":
        try:
            remap_graph_nodes(args.wiki_root, json.loads(args.mapping.read_text(encoding="utf-8")))
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    elif args.command == "rebuild-index":
        rebuild_index(args.wiki_root)
    elif args.command == "topic-backfill":
        topic_backfill(args.wiki_root)
    elif args.command == "checkpoint-save":
        checkpoint_save(
            args.wiki_root,
            args.task_id,
            args.item,
            status="failed" if args.failed else "completed",
        )
    elif args.command == "checkpoint-load":
        checkpoint_load(args.wiki_root, args.task_id)
    elif args.command == "checkpoint-clear":
        checkpoint_clear(args.wiki_root, args.task_id)
    elif args.command == "checkpoint-set-meta":
        checkpoint_set_meta(args.wiki_root, args.task_id, args.key, args.value)
    elif args.command == "checkpoint-get-meta":
        checkpoint_get_meta(args.wiki_root, args.task_id, args.key)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    configure_utf8_stdio()
    main()
