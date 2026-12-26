import json

import pytest

from nir_plc.provenance import build_provenance, render_provenance


def _project(root):
    package = root / "src" / "nir_plc"
    tests = root / "tests"
    package.mkdir(parents=True)
    tests.mkdir()
    (package / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    (tests / "test_module.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname='sample'\n", encoding="utf-8")
    (root / "README.md").write_text("# Sample\n", encoding="utf-8")


def test_provenance_manifest_is_deterministic_and_contains_relative_hashes(tmp_path) -> None:
    _project(tmp_path)
    first = build_provenance(tmp_path, source_revision="a" * 40)
    second = build_provenance(tmp_path, source_revision="a" * 40)

    assert first == second
    assert list(first["file_sha256"]) == sorted(first["file_sha256"])
    assert "src/nir_plc/module.py" in first["file_sha256"]
    assert "tests/test_module.py" in first["file_sha256"]
    assert str(tmp_path.resolve()) not in render_provenance(first)
    assert json.loads(render_provenance(first)) == first


def test_source_change_changes_only_affected_file_digest(tmp_path) -> None:
    _project(tmp_path)
    before = build_provenance(tmp_path, source_revision="b" * 40)
    (tmp_path / "src" / "nir_plc" / "module.py").write_text("VALUE = 2\n", encoding="utf-8")
    after = build_provenance(tmp_path, source_revision="b" * 40)

    assert (
        before["file_sha256"]["src/nir_plc/module.py"]
        != after["file_sha256"]["src/nir_plc/module.py"]
    )
    assert before["file_sha256"]["README.md"] == after["file_sha256"]["README.md"]


def test_provenance_requires_revision_and_a_nonempty_project_tree(tmp_path) -> None:
    with pytest.raises(ValueError, match="source_revision"):
        build_provenance(tmp_path, source_revision=" ")
    with pytest.raises(ValueError, match="no source"):
        build_provenance(tmp_path, source_revision="c" * 40)


def test_render_rejects_unknown_provenance_version() -> None:
    with pytest.raises(ValueError, match="unsupported"):
        render_provenance({"provenance_version": 99})
