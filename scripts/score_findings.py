#!/usr/bin/env python3
"""Score normalized reviewer findings against an external gold file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from normalize_findings import load_normalized


ACTIONABLE_FINDING_TYPES = {
    "initial",
    "remaining",
    "missed-initial",
    "fix-induced",
    "new-scope",
    "regression",
}
ACTIONABLE_STATUSES = {"validated", "commented", "remaining"}
ACTIONABLE_STATUSES.update({"missed-initial", "fix-induced", "new-scope", "regression"})
SEVERITIES = {"critical", "high", "medium", "low", "info"}


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"input file does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def _load_gold(path: Path) -> tuple[str, str, list[dict[str, Any]]]:
    data = _load_json(path)
    if not isinstance(data, dict):
        raise ValueError(
            "gold input must be an object with case_id, case_revision, and defects"
        )

    case_id = data.get("case_id")
    case_revision = data.get("case_revision")
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("gold input case_id must be non-empty")
    if not isinstance(case_revision, str) or not case_revision.strip():
        raise ValueError("gold input case_revision must be non-empty")

    defects = data.get("defects")
    if not isinstance(defects, list):
        raise ValueError("gold input must contain a defects list")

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
        severity = defect.get("severity", "medium")
        if severity not in SEVERITIES:
            raise ValueError(f"gold defect {index}.severity is invalid")
        result.append(
            {
                "defect_id": defect_id.strip(),
                "severity": severity,
                "location": {
                    "path": path_value.strip().replace("\\", "/"),
                    "start_line": start_line,
                    "end_line": location.get("end_line", start_line),
                },
            }
        )
    return case_id.strip(), case_revision.strip(), result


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


class _FlowEdge:
    __slots__ = ("to", "reverse", "capacity", "cost")

    def __init__(self, to: int, reverse: int, capacity: int, cost: int) -> None:
        self.to = to
        self.reverse = reverse
        self.capacity = capacity
        self.cost = cost


def _add_flow_edge(
    graph: list[list[_FlowEdge]],
    source: int,
    target: int,
    cost: int,
) -> None:
    forward = _FlowEdge(target, len(graph[target]), 1, cost)
    reverse = _FlowEdge(source, len(graph[source]), 0, -cost)
    graph[source].append(forward)
    graph[target].append(reverse)


def _maximum_matches(
    predictions: list[dict[str, Any]],
    defects: list[dict[str, Any]],
    line_tolerance: int,
) -> list[tuple[int, int, int]]:
    """Return a deterministic minimum-distance maximum-cardinality matching."""

    ordered_predictions = sorted(
        enumerate(predictions),
        key=lambda item: (
            item[1]["location"]["path"],
            item[1]["location"]["start_line"],
            item[1]["location"]["end_line"],
            item[1]["finding_id"],
            item[0],
        ),
    )
    ordered_defects = sorted(
        enumerate(defects),
        key=lambda item: (
            item[1]["location"]["path"],
            item[1]["location"]["start_line"],
            item[1]["location"]["end_line"],
            item[1]["defect_id"],
            item[0],
        ),
    )

    prediction_count = len(ordered_predictions)
    defect_count = len(ordered_defects)
    source = 0
    first_prediction = 1
    first_defect = first_prediction + prediction_count
    sink = first_defect + defect_count
    graph: list[list[_FlowEdge]] = [[] for _ in range(sink + 1)]

    for prediction_index in range(prediction_count):
        _add_flow_edge(graph, source, first_prediction + prediction_index, 0)
    for defect_index in range(defect_count):
        _add_flow_edge(graph, first_defect + defect_index, sink, 0)
    for prediction_index, (_, prediction) in enumerate(ordered_predictions):
        for defect_index, (_, defect) in enumerate(ordered_defects):
            distance = _match_distance(prediction, defect, line_tolerance)
            if distance is not None:
                _add_flow_edge(
                    graph,
                    first_prediction + prediction_index,
                    first_defect + defect_index,
                    distance,
                )

    node_count = len(graph)
    while True:
        distances: list[int | None] = [None] * node_count
        previous: list[tuple[int, int] | None] = [None] * node_count
        distances[source] = 0

        # Bellman-Ford handles the negative reverse edges created by an
        # earlier augmentation. The graph is small per review and this keeps
        # the matching implementation dependency-free and deterministic.
        for _ in range(node_count - 1):
            changed = False
            for node, distance in enumerate(distances):
                if distance is None:
                    continue
                for edge_index, edge in enumerate(graph[node]):
                    if edge.capacity <= 0 or distances[edge.to] is not None and (
                        distance + edge.cost >= distances[edge.to]
                    ):
                        continue
                    distances[edge.to] = distance + edge.cost
                    previous[edge.to] = (node, edge_index)
                    changed = True
            if not changed:
                break

        if distances[sink] is None:
            break

        node = sink
        while node != source:
            predecessor = previous[node]
            if predecessor is None:
                raise RuntimeError("matching path reconstruction failed")
            previous_node, edge_index = predecessor
            edge = graph[previous_node][edge_index]
            edge.capacity -= 1
            graph[node][edge.reverse].capacity += 1
            node = previous_node

    matches: list[tuple[int, int, int]] = []
    for prediction_index, (original_prediction_index, _) in enumerate(ordered_predictions):
        node = first_prediction + prediction_index
        for edge in graph[node]:
            if (
                first_defect <= edge.to < sink
                and edge.cost >= 0
                and edge.capacity == 0
            ):
                defect_index = edge.to - first_defect
                original_defect_index = ordered_defects[defect_index][0]
                matches.append(
                    (original_prediction_index, original_defect_index, edge.cost)
                )
                break
    return matches


def score(
    predictions: list[dict[str, Any]],
    defects: list[dict[str, Any]],
    line_tolerance: int = 3,
) -> dict[str, Any]:
    if line_tolerance < 0:
        raise ValueError("line tolerance must not be negative")

    actionable_predictions = [
        prediction
        for prediction in predictions
        if prediction.get("finding_type") in ACTIONABLE_FINDING_TYPES
        and prediction.get("status") in ACTIONABLE_STATUSES
    ]
    ignored_predictions = [
        prediction["finding_id"]
        for prediction in predictions
        if not (
            prediction.get("finding_type") in ACTIONABLE_FINDING_TYPES
            and prediction.get("status") in ACTIONABLE_STATUSES
        )
    ]

    matches_by_prediction = {
        prediction_index: (defect_index, distance)
        for prediction_index, defect_index, distance in _maximum_matches(
            actionable_predictions,
            defects,
            line_tolerance,
        )
    }
    matched_defects = {
        defect_index for defect_index, _ in matches_by_prediction.values()
    }
    matches: list[dict[str, Any]] = []
    false_positives: list[str] = []

    for prediction_index, prediction in enumerate(actionable_predictions):
        match = matches_by_prediction.get(prediction_index)
        if match is None:
            false_positives.append(prediction["finding_id"])
            continue

        defect_index, distance = match
        defect = defects[defect_index]
        matches.append(
            {
                "finding_id": prediction["finding_id"],
                "defect_id": defect["defect_id"],
                "line_distance": distance,
                "severity_match": prediction["severity"] == defect["severity"],
            }
        )

    matches.sort(key=lambda item: (item["finding_id"], item["defect_id"]))
    false_positives.sort()

    true_positives = len(matches)
    false_positive_count = len(false_positives)
    false_negative_count = len(defects) - true_positives
    precision = (
        true_positives / len(actionable_predictions)
        if actionable_predictions
        else 0.0
    )
    recall = (
        true_positives / len(defects)
        if defects
        else (1.0 if not actionable_predictions else 0.0)
    )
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
            "predictions": len(actionable_predictions),
            "ignored_predictions": len(ignored_predictions),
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
        "ignored_predictions": sorted(ignored_predictions),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", required=True, type=Path)
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--case-revision", required=True)
    parser.add_argument("--line-tolerance", type=int, default=3)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()

    try:
        predictions = load_normalized(args.predictions)["findings"]
        gold_case_id, gold_case_revision, defects = _load_gold(args.gold)
        if gold_case_id != args.case_id.strip():
            raise ValueError(
                f"gold case_id {gold_case_id!r} does not match expected {args.case_id!r}"
            )
        if gold_case_revision != args.case_revision.strip():
            raise ValueError(
                "gold case_revision does not match the expected case revision"
            )
        mismatched = [
            finding["finding_id"]
            for finding in predictions
            if finding["head_sha"] != args.case_revision.strip()
        ]
        if mismatched:
            raise ValueError(
                "prediction head_sha does not match the expected case revision: "
                + ", ".join(mismatched)
            )
        result = score(predictions, defects, args.line_tolerance)
        result["case_id"] = args.case_id.strip()
        result["case_revision"] = args.case_revision.strip()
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
