#!/usr/bin/env python3
"""Normalize reviewer output into the protocol-v1 Finding shape."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SEVERITIES = {"critical", "high", "medium", "low", "info"}
CONFIDENCES = {"high", "medium", "low"}
STATUSES = {
    "candidate",
    "validated",
    "commented",
    "remaining",
    "fixed",
    "missed-initial",
    "fix-induced",
    "new-scope",
    "regression",
    "false-positive",
    "accepted-tradeoff",
}
CATEGORIES = {
    "correctness",
    "compatibility",
    "security",
    "data",
    "performance",
    "operations",
    "tests",
    "maintainability",
}


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"input file does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _location(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("location must be an object")

    path = _required_text(value.get("path"), "location.path").replace("\\", "/")
    path_parts = Path(path).parts
    if (
        path.startswith("/")
        or path == ".."
        or path.startswith("../")
        or any(part == ".." for part in path_parts)
        or re.match(r"^[A-Za-z]:/", path) is not None
    ):
        raise ValueError("location.path must be repository-relative")

    start_line = value.get("start_line")
    if isinstance(start_line, bool) or not isinstance(start_line, int) or start_line < 1:
        raise ValueError("location.start_line must be a positive integer")

    end_line = value.get("end_line", start_line)
    if isinstance(end_line, bool) or not isinstance(end_line, int) or end_line < start_line:
        raise ValueError("location.end_line must be an integer >= start_line")

    result: dict[str, Any] = {
        "path": path,
        "start_line": start_line,
        "end_line": end_line,
    }
    if "side" in value:
        side = value["side"]
        if side not in {"base", "head"}:
            raise ValueError("location.side must be base or head")
        result["side"] = side
    return result


def normalize_finding(raw: Any, index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"finding {index} must be an object")

    finding: dict[str, Any] = {
        "finding_id": _required_text(raw.get("finding_id"), f"finding {index}.finding_id"),
        "finding_type": raw.get("finding_type"),
        "head_sha": _required_text(raw.get("head_sha"), f"finding {index}.head_sha"),
        "severity": raw.get("severity"),
        "confidence": raw.get("confidence"),
        "location": _location(raw.get("location")),
        "evidence": _required_text(raw.get("evidence"), f"finding {index}.evidence"),
        "trigger": _required_text(raw.get("trigger"), f"finding {index}.trigger"),
        "impact": _required_text(raw.get("impact"), f"finding {index}.impact"),
        "correction_direction": _required_text(
            raw.get("correction_direction"),
            f"finding {index}.correction_direction",
        ),
        "status": raw.get("status"),
    }

    if finding["severity"] not in SEVERITIES:
        raise ValueError(f"finding {index}.severity is invalid")
    if finding["finding_type"] not in {
        "initial",
        "remaining",
        "fixed",
        "missed-initial",
        "fix-induced",
        "new-scope",
        "regression",
        "false-positive",
        "accepted-tradeoff",
    }:
        raise ValueError(f"finding {index}.finding_type is invalid")
    if finding["confidence"] not in CONFIDENCES:
        raise ValueError(f"finding {index}.confidence is invalid")
    if finding["status"] not in STATUSES:
        raise ValueError(f"finding {index}.status is invalid")

    if "category" in raw:
        category = raw["category"]
        if category not in CATEGORIES:
            raise ValueError(f"finding {index}.category is invalid")
        finding["category"] = category

    if "related_finding_ids" in raw:
        related = raw["related_finding_ids"]
        if not isinstance(related, list) or not all(
            isinstance(item, str) and item.strip() for item in related
        ):
            raise ValueError(f"finding {index}.related_finding_ids is invalid")
        normalized_related = [item.strip() for item in related]
        if len(set(normalized_related)) != len(normalized_related):
            raise ValueError(f"finding {index}.related_finding_ids is invalid")
        finding["related_finding_ids"] = normalized_related

    return finding


def normalize_document(data: Any) -> dict[str, list[dict[str, Any]]]:
    raw_findings = data.get("findings") if isinstance(data, dict) else data
    if not isinstance(raw_findings, list):
        raise ValueError("input must be a list or an object with a findings list")
    findings = [
        normalize_finding(raw_finding, index)
        for index, raw_finding in enumerate(raw_findings, start=1)
    ]
    finding_ids = [finding["finding_id"] for finding in findings]
    if len(set(finding_ids)) != len(finding_ids):
        raise ValueError("finding IDs must be unique")
    return {
        "findings": findings
    }


def load_normalized(path: Path) -> dict[str, list[dict[str, Any]]]:
    return normalize_document(_load_json(path))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="raw reviewer JSON")
    parser.add_argument("-o", "--output", type=Path, help="normalized JSON output")
    args = parser.parse_args()

    try:
        normalized = load_normalized(args.input)
    except ValueError as exc:
        print(f"normalize_findings: {exc}", file=sys.stderr)
        return 2

    payload = json.dumps(normalized, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
