import json
import sys
from hashlib import sha256
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from _paths import initialize_directories, load_paths, resolve_runtime_path, toml_paths_payload
from archive_idea_batch import archive


def test_archive_requires_an_idea_and_preserves_old_bytes(tmp_path):
    code, vault, data = (tmp_path / name for name in ("code", "vault", "data"))
    code.mkdir()
    config = code / "paths.toml"
    config.write_text(f'[wiki]\nroot_dir = "{vault.as_posix()}"\nexperiments = true\n'
                      f'[data]\ndata_dir = "{data.as_posix()}"\n')
    paths = load_paths(config_path=config, project_root=code)
    source = tmp_path / "observations"
    source.mkdir()
    (source / "data").mkdir()
    (source / "data/result").write_text("first")
    with pytest.raises(ValueError, match="no existing wiki idea"):
        archive(paths, "example", "pilot", source)
    assert not data.exists()
    (vault / "wiki/ideas").mkdir(parents=True)
    (vault / "wiki/ideas/example.md").touch()
    for invalid_slug in ("example/nested", "example\\nested", "example "):
        with pytest.raises(ValueError, match="wiki idea slug"):
            archive(paths, invalid_slug, "pilot", source)
    assert not data.exists()
    assert resolve_runtime_path("@idea-experiments/example", paths, role="test") == vault / "experiments/example"
    assert not (vault / "experiments").exists()
    with pytest.raises(ValueError, match="escapes"):
        resolve_runtime_path("@idea-data/example/../other", paths, role="test")
    status, target, count = archive(paths, "example", "pilot", source)
    assert (status, count) == ("archived", 1)
    assert (target / "data/result").read_text() == "first"
    assert "data/result" in json.loads((target / "manifest.json").read_text())["sha256"]
    assert archive(paths, "example", "pilot", source)[0] == "already archived"
    (source / "data/result").write_text("second")
    with pytest.raises(ValueError, match="existing batch differs"):
        archive(paths, "example", "pilot", source)
    assert (target / "data/result").read_text() == "first"
    assert "[data]" in toml_paths_payload(config, vault / "wiki", vault / "raw")


def test_archive_retries_legacy_batches_and_reserves_root_manifest(tmp_path):
    code, vault, data, source = (tmp_path / name for name in ("code", "vault", "data", "source"))
    code.mkdir()
    source.mkdir()
    config = code / "paths.toml"
    config.write_text(f'[wiki]\nroot_dir = "{vault.as_posix()}"\n'
                      f'[data]\ndata_dir = "{data.as_posix()}"\n')
    paths = load_paths(config_path=config, project_root=code)
    (vault / "wiki/ideas").mkdir(parents=True)
    (vault / "wiki/ideas/example.md").touch()
    target = data / "example/batches/legacy"
    (target / "files").mkdir(parents=True)
    for path in (target / "files/manifest.json", source / "manifest.json"):
        path.write_bytes(b"source manifest")
    (target / "manifest.json").write_text(json.dumps({
        "idea": "example", "batch": "legacy", "sha256": {
            "manifest.json": sha256(b"source manifest").hexdigest(),
        },
    }))
    assert archive(paths, "example", "legacy", source) == ("already archived", target, 1)
    with pytest.raises(ValueError, match="reserved at the batch root"):
        archive(paths, "example", "new", source)
    assert not (target.parent / "new").exists()


@pytest.mark.parametrize("experiment_key", ["experiment", "experiments", "experiences"])
def test_idea_aliases_use_only_toml_paths(tmp_path, monkeypatch, experiment_key):
    code, vault, data = (tmp_path / name for name in ("code", "vault", "data"))
    code.mkdir()
    config = code / "paths.toml"
    config.write_text(f'[wiki]\nroot_dir = "{vault.as_posix()}"\n{experiment_key} = true\n'
                      f'beamer = false\n[data]\ndata_dir = "{data.as_posix()}"\n')
    (vault / "wiki/ideas").mkdir(parents=True)
    (vault / "wiki/ideas/example.md").touch()
    monkeypatch.setenv("LLM_WIKI_WIKI_ROOT", str(tmp_path / "external-wiki"))
    monkeypatch.setenv("LLM_WIKI_EXPERIMENT_ROOT", str(tmp_path / "external-experiments"))
    monkeypatch.setenv("LLM_WIKI_DATA_ROOT", str(tmp_path / "external-data"))

    paths = load_paths(config_path=config, project_root=code)
    index = resolve_runtime_path("@idea-experiments/example/index.md", paths, role="test")
    assert index == vault / experiment_key / "example/index.md"
    assert resolve_runtime_path("@exp/example/", paths, role="test") == index.parent
    report = "01-baseline/2026-12-09-control.md"
    assert resolve_runtime_path(f"@exp/example/{report}", paths, role="test") == index.parent / report
    assert resolve_runtime_path("@idea-data/example", paths, role="test") == data / "example"
    assert not (vault / experiment_key).exists()
    initialize_directories(paths)
    assert (vault / experiment_key).is_dir()
    assert not index.parent.exists()
    assert not (vault / "beamer").exists()
    assert not data.exists()


def test_idea_index_works_without_a_data_archive(tmp_path):
    code, vault = tmp_path / "code", tmp_path / "vault"
    code.mkdir()
    config = code / "paths.toml"
    config.write_text(f'[wiki]\nroot_dir = "{vault.as_posix()}"\nexperiments = true\n'
                      '[data]\ndata_dir = ""\n')
    (vault / "wiki/ideas").mkdir(parents=True)
    (vault / "wiki/ideas/example.md").touch()
    paths = load_paths(config_path=config, project_root=code)

    assert resolve_runtime_path("@idea-experiments/example/index.md", paths, role="test") == (
        vault / "experiments/example/index.md"
    )
    with pytest.raises(ValueError, match=r"\[data\]\.data_dir"):
        resolve_runtime_path("@idea-data/example", paths, role="test")
