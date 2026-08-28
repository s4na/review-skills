#!/usr/bin/env python3
"""Validate the repository's static contracts without third-party dependencies."""

from __future__ import annotations

import json
import py_compile
import sys
from pathlib import Path

from run_blind_eval import RESERVED_INPUT_NAMES


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = [
    ROOT / ".codex-plugin/plugin.json",
    ROOT / "skills/pr-review/SKILL.md",
    ROOT / "skills/pr-review/references/protocol-v1.md",
    ROOT / "skills/pr-review/references/schemas/finding.schema.json",
    ROOT / "skills/pr-review/references/schemas/review-state.schema.json",
    ROOT / "skills/pr-review/references/schemas/eval-run.schema.json",
    ROOT / "skills/pr-review/references/schemas/review-packet.schema.json",
    ROOT / "scripts/normalize_findings.py",
    ROOT / "scripts/score_findings.py",
    ROOT / "scripts/run_blind_eval.py",
]


def _load(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {path}: {exc}") from exc


def main() -> int:
    errors: list[str] = []
    for path in REQUIRED_FILES:
        if not path.exists():
            errors.append(f"missing required file: {path.relative_to(ROOT)}")

    skill_path = ROOT / "skills/pr-review/SKILL.md"
    if skill_path.exists() and "[TODO:" in skill_path.read_text(encoding="utf-8"):
        errors.append("skill contains an unfinished TODO placeholder")

    plugin_path = ROOT / ".codex-plugin/plugin.json"
    if plugin_path.exists():
        try:
            plugin = _load(plugin_path)
            if not isinstance(plugin, dict):
                errors.append("plugin manifest must be an object")
            else:
                for field in ("name", "version", "description", "author", "interface"):
                    if not plugin.get(field):
                        errors.append(f"plugin manifest is missing {field}")
                if plugin.get("skills") != "./skills/":
                    errors.append("plugin manifest skills must point to ./skills/")
        except ValueError as exc:
            errors.append(str(exc))

    schema_paths = sorted(
        (ROOT / "skills/pr-review/references/schemas").glob("*.json")
    )
    for path in schema_paths:
        try:
            schema = _load(path)
            if not isinstance(schema, dict) or "$schema" not in schema or "required" not in schema:
                errors.append(f"schema is missing required metadata: {path.relative_to(ROOT)}")
        except ValueError as exc:
            errors.append(str(exc))

    case_root = ROOT / "evals/cases"
    if case_root.exists():
        for path in case_root.rglob("*"):
            if path.is_file() and path.name.lower() in RESERVED_INPUT_NAMES:
                errors.append(
                    f"gold labels must stay outside reviewer case directories: {path.relative_to(ROOT)}"
                )

        for manifest_path in case_root.rglob("case.json"):
            try:
                manifest = _load(manifest_path)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not isinstance(manifest, dict):
                errors.append(f"case manifest must be an object: {manifest_path.relative_to(ROOT)}")
                continue
            files = manifest.get("files", [])
            if not isinstance(files, list):
                errors.append(f"case manifest files must be a list: {manifest_path.relative_to(ROOT)}")
                continue
            for declared in files:
                if not isinstance(declared, str):
                    continue
                normalized_declared = declared.strip().replace("\\", "/")
                relative = Path(normalized_declared)
                if relative.name.lower() in RESERVED_INPUT_NAMES:
                    errors.append(
                        "case manifest declares a reserved hidden-input filename: "
                        f"{manifest_path.relative_to(ROOT)} -> {declared}"
                    )
                if relative.is_absolute() or ".." in relative.parts:
                    errors.append(
                        "case manifest declares a non-relative input path: "
                        f"{manifest_path.relative_to(ROOT)} -> {declared}"
                    )
                elif not (manifest_path.parent / relative).is_file():
                    errors.append(
                        "case manifest declares a missing input file: "
                        f"{manifest_path.relative_to(ROOT)} -> {declared}"
                    )

    for path in sorted((ROOT / "scripts").glob("*.py")):
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(str(exc))

    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print("Repository contracts are valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
