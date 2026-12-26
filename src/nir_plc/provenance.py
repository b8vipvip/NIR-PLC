"""Deterministic source and build-input provenance manifests."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

PROVENANCE_VERSION = 1
_INCLUDED_PATHS = (
    "src/nir_plc",
    "tests",
    "docs",
    "config",
    "schemas",
    ".github/workflows",
    "pyproject.toml",
    "README.md",
    "requirements-build.txt",
    "requirements-dev.txt",
)
_EXCLUDED_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist"}
_TOOL_DISTRIBUTIONS = ("setuptools", "pytest", "ruff")


def _distribution_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "not-installed"


def _source_files(root: Path) -> tuple[Path, ...]:
    files: list[Path] = []
    for relative in _INCLUDED_PATHS:
        candidate = root / relative
        if candidate.is_file():
            files.append(candidate)
        elif candidate.is_dir():
            for path in candidate.rglob("*"):
                if not path.is_file() or any(part in _EXCLUDED_DIRS for part in path.parts):
                    continue
                files.append(path)
    return tuple(sorted(set(files), key=lambda path: path.relative_to(root).as_posix()))


def build_provenance(source_root: Path, *, source_revision: str) -> dict[str, Any]:
    """Build a deterministic manifest without timestamps or absolute paths."""
    if not isinstance(source_revision, str) or not source_revision.strip():
        raise ValueError("source_revision is required")
    root = source_root.resolve()
    if not root.is_dir():
        raise ValueError("source_root must be an existing directory")

    file_digests = {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in _source_files(root)
    }
    if not file_digests:
        raise ValueError("no source or configuration files found for provenance")

    return {
        "provenance_version": PROVENANCE_VERSION,
        "source_revision": source_revision,
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
        },
        "tool_versions": {
            name: _distribution_version(name) for name in _TOOL_DISTRIBUTIONS
        },
        "file_sha256": file_digests,
    }


def render_provenance(manifest: dict[str, Any]) -> str:
    """Serialize provenance with stable key and file ordering."""
    if manifest.get("provenance_version") != PROVENANCE_VERSION:
        raise ValueError("unsupported provenance manifest version")
    return json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--revision", default=None)
    parser.add_argument("--output", type=Path, default=Path("build-provenance.json"))
    args = parser.parse_args()
    revision = args.revision or os.environ.get("GITHUB_SHA")
    manifest = build_provenance(args.root, source_revision=revision or "")
    args.output.write_text(render_provenance(manifest), encoding="utf-8")


if __name__ == "__main__":
    main()
