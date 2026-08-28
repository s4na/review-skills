#!/usr/bin/env python3
"""Score normalized reviewer findings against an external gold file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from normalize_findings import load_normalized


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"input file does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def _load_defects(path: Path) -> list[dict[str, Any]]:
    data = _load_json(path)
    defects = data.get("defects") if isinstance(data, dict) else data
    if not isinstance(defects, list):
        raise ValueError("gold input must be a list or an object with a defects list")

    result: list[dict[str, Any]] = []
    for index, defect in enumerate(defects, start=1):
        if not isinstance(defect, dict):
            raise ValueError(f"gold defect {index} must be an object")
        defect_id = defect.get("defect_id")
        location = defect.get("location")
        if not isinstance(defect_id, str) or not defect_id.strip():
            raise ValueError(f"gold defect {index}.defect_id must be non-empty")
        if not isinstance(location, dict):
            raise ValueError(f"gold defect {index}.location must be an object")
        path_value = location.get("path")
        start_line = location.get("start_line")
        if not isinstance(path_value, str) or not path_value.strip():
            raise ValueError(f"gold defect {index}.location.path must be non-empty")
        if isinstance(start_line, bool) or not isinstance(start_line, int) or start_line < 1:
            raise ValueError(f"gold defect {index}.location.start_line must be positive")
        result.append(
            {
                "defect_id": defect_id.strip(),
                "severity": defect.get("severity", "medium"),
                "location": {
                    "path": path_value.strip().replace("\\", "/"),
                    "start_line": start_line,
                    "end_line": location.get("end_line", start_line),
                },
            }
        )
    return result


def _match_distance(
    prediction: dict[str, Any],
    defect: dict[str, Any],
    line_tolerance: int,
) -> int | None:
    predicted_location = prediction["location"]
    defect_location = defect["location"]
    if predicted_location["path"] != defect_location["path"]:
        return None
    distance = abs(predicted_location["start_line"] - defect_location["start_line"])
    if distance > line_tolerance:
        return None
    return distance


def score(
    predictions: list[dict[str, Any]],
    defects: list[dict[str, Any]],
    line_tolerance: int = 3,
) -> dict[str, Any]:
    if line_tolerance < 0:
        raise ValueError("line tolerance must not be negative")

    matched_defects: set[int] = set()
    matches: list[dict[str, Any]] = []
    false_positives: list[str] = []

    for prediction in predictions:
        candidates = [
            (distance, index)
            for index, defect in enumerate(defects)
            if index not in matched_defects
            for distance in [_match_distance(prediction, defect, line_tolerance)]
            if distance is not None
        ]
        if not candidates:
            false_positives.append(prediction["finding_id"])
            continue

        distance, defect_index = min(candidates)
        matched_defects.add(defect_index)
        defect = defects[defect_index]
        matches.append(
            {
                "finding_id": prediction["finding_id"],
                "defect_id": defect["defect_id"],
                "line_distance": distance,
                "severity_match": prediction["severity"] == defect["severity"],
            }
        )

    true_positives = len(matches)
    false_positive_count = len(false_positives)
    false_negative_count = len(defects) - true_positives
    precision = true_positives / len(predictions) if predictions else 0.0
    recall = true_positives / len(defects) if defects else (1.0 if not predictions else 0.0)
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )

    high_priority_indexes = {
        index
        for index, defect in enumerate(defects)
        if defect["severity"] in {"critical", "high"}
    }
    matched_high_priority = high_priority_indexes.intersection(matched_defects)
    high_priority_recall = (
        len(matched_high_priority) / len(high_priority_indexes)
        if high_priority_indexes
        else 1.0
    )

    return {
        "metrics": {
            "predictions": len(predictions),
            "gold_defects": len(defects),
            "true_positives": true_positives,
            "false_positives": false_positive_count,
            "false_negatives": false_negative_count,
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
            "critical_high_recall": round(high_priority_recall, 6),
            "signal_to_noise_ratio": (
                round(true_positives / false_positive_count, 6)
                if false_positive_count
                else None
            ),
        },
        "matches": matches,
        "false_positives": false_positives,
        "false_negatives": [
            defects[index]["defect_id"]
            for index in range(len(defects))
            if index not in matched_defects
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", required=True, type=Path)
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--line-tolerance", type=int, default=3)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()

    try:
        predictions = load_normalized(args.predictions)["findings"]
        defects = _load_defects(args.gold)
        result = score(predictions, defects, args.line_tolerance)
    except ValueError as exc:
        print(f"score_findings: {exc}", file=sys.stderr)
        return 2

    payload = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
