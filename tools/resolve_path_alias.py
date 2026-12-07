#!/usr/bin/env python3
"""Resolve llm-wiki runtime path aliases.

This is the supported CLI for checking aliases such as ``@configured`` and
``@configured-sources-papers``. Do not import path helpers from ``_env``;
environment loading and runtime path resolution are separate concerns.

Purpose:
    Turn llm-wiki runtime aliases into absolute paths before using normal shell
    commands that do not understand aliases.

Inputs:
    Aliases or paths. With no positional arguments, common aliases are printed.
    Content aliases require their own configured external root. Pass only the
    aliases needed by the task; unrelated content roots are not required.
    Explicit file paths and project/cache aliases remain available without
    content configuration. A root need not exist yet (for initialization).

Writes:
    Nothing by default; --create-dirs creates configured directories. Results are printed as tab-separated text or JSON.

Usage:
    uv run python -X utf8 tools/resolve_path_alias.py
    uv run python -X utf8 tools/resolve_path_alias.py @configured @raw-root
    uv run python -X utf8 tools/resolve_path_alias.py --json @configured-sources-papers
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from _cli_io import configure_utf8_stdio
from _paths import DEFAULT_CONFIG_PATH, load_paths, resolve_runtime_path, initialize_directories

DEFAULT_ALIASES = [
    "@project-root",
    "@configured",
    "@raw-root",
    "@configured-sources",
    "@configured-sources-papers",
    "@mineru-cache",
]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Aliases or paths to resolve. Defaults to common llm-wiki aliases.",
    )
    parser.add_argument(
        "--paths-config",
        default=DEFAULT_CONFIG_PATH,
        type=Path,
        help="Path config TOML (default: config/paths.toml).",
    )
    parser.add_argument(
        "--create-dirs", action="store_true",
        help="Explicitly create wiki/ and enabled [wiki] directories after validation.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON.",
    )
    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    try:
        runtime_paths = load_paths(config_path=args.paths_config)
        requested = args.paths or [
            *(alias for alias in DEFAULT_ALIASES
              if alias != "@raw-root" or runtime_paths.raw_root_configured),
            *(f"@directory/{name}" for name in runtime_paths.directories if name != "wiki"),
            *(["@paper-root"] if runtime_paths.paper_root is not None else []),
            *(["@experiment-root"] if runtime_paths.experiment_root is not None else []),
            *(["@output-root"] if runtime_paths.output_root is not None else []),
            *(["@data-root"] if runtime_paths.data_root is not None else []),
        ]
        resolved = {
            value: str(resolve_runtime_path(
                value, runtime_paths, role="path-alias", require_external=True
            ))
            for value in requested
        }
        if args.create_dirs:
            initialize_directories(runtime_paths)
    except Exception as exc:
        if args.json:
            print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        else:
            print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    if args.json:
        payload = {
            "status": "ok",
            "config_path": str(runtime_paths.config_path),
            "used_config": runtime_paths.used_config,
            "paths": resolved,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    for key, value in resolved.items():
        print(f"{key}\t{value}")


if __name__ == "__main__":
    configure_utf8_stdio()
    main()
