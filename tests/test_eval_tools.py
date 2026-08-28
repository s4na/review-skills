from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def run_script(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


class EvaluationToolTest(unittest.TestCase):
    def test_normalize_findings_accepts_document_and_normalizes_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            raw_path = directory_path / "raw.json"
            raw_path.write_text(
                json.dumps(
                    {
                        "findings": [
                            {
                                "finding_id": "f-1",
                                "finding_type": "initial",
                                "head_sha": "head-1",
                                "severity": "high",
                                "confidence": "high",
                                "location": {
                                    "path": "src\\service.py",
                                    "start_line": 4,
                                },
                                "evidence": "The authorization branch omits admins.",
                                "trigger": "An admin reads a document.",
                                "impact": "A permitted request is rejected.",
                                "correction_direction": "Include the admin role in the permission predicate.",
                                "status": "validated",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            result = run_script("normalize_findings.py", str(raw_path))

            self.assertEqual(result.returncode, 0, result.stderr)
            normalized = json.loads(result.stdout)
            self.assertEqual(normalized["findings"][0]["location"]["path"], "src/service.py")
            self.assertEqual(normalized["findings"][0]["location"]["end_line"], 4)

    def test_score_findings_matches_by_location_and_counts_false_positive(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            gold_path = directory_path / "gold.json"
            predictions_path = directory_path / "predictions.json"
            gold_path.write_text(
                json.dumps(
                    {
                        "defects": [
                            {
                                "defect_id": "admin-denied",
                                "severity": "high",
                                "location": {"path": "service.py", "start_line": 9},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            predictions_path.write_text(
                json.dumps(
                    {
                        "findings": [
                            {
                                "finding_id": "f-1",
                                "finding_type": "initial",
                                "head_sha": "head-1",
                                "severity": "high",
                                "confidence": "high",
                                "location": {"path": "service.py", "start_line": 10},
                                "evidence": "evidence",
                                "trigger": "trigger",
                                "impact": "impact",
                                "correction_direction": "fix",
                                "status": "validated",
                            },
                            {
                                "finding_id": "f-2",
                                "finding_type": "initial",
                                "head_sha": "head-1",
                                "severity": "low",
                                "confidence": "medium",
                                "location": {"path": "README.md", "start_line": 1},
                                "evidence": "evidence",
                                "trigger": "trigger",
                                "impact": "impact",
                                "correction_direction": "fix",
                                "status": "validated",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )

            result = run_script(
                "score_findings.py",
                "--gold",
                str(gold_path),
                "--predictions",
                str(predictions_path),
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            metrics = json.loads(result.stdout)["metrics"]
            self.assertEqual(metrics["true_positives"], 1)
            self.assertEqual(metrics["false_positives"], 1)
            self.assertEqual(metrics["false_negatives"], 0)
            self.assertEqual(metrics["critical_high_recall"], 1.0)

    def test_blind_runner_does_not_pass_model_identity_or_gold_path_to_reviewer(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            case_dir = root / "case"
            output_dir = root / "output"
            case_dir.mkdir()
            (root / "gold.json").write_text("secret", encoding="utf-8")
            (case_dir / "gold.yaml").write_text("secret", encoding="utf-8")
            (case_dir / "peer.json").write_text("peer", encoding="utf-8")
            (case_dir / "case.json").write_text(
                json.dumps(
                    {
                        "case_id": "test-case",
                        "head_sha": "fixture-head",
                        "files": ["input.txt"],
                    }
                ),
                encoding="utf-8",
            )
            (case_dir / "input.txt").write_text("input", encoding="utf-8")
            reviewer = root / "reviewer.py"
            reviewer.write_text(
                textwrap.dedent(
                    """
                    import argparse
                    import json
                    import os
                    from pathlib import Path

                    parser = argparse.ArgumentParser()
                    parser.add_argument("--case-dir")
                    parser.add_argument("--output")
                    args = parser.parse_args()
                    Path(args.output).write_text(
                        json.dumps({
                            "findings": [],
                            "case_dir": args.case_dir,
                            "output_path": args.output,
                            "staged_files": sorted(
                                path.name for path in Path(args.case_dir).iterdir()
                            ),
                            "parent_gold_files": [
                                str(path)
                                for path in Path(args.case_dir).parents[1].glob("gold.json")
                            ],
                            "model_env": os.environ.get("PR_REVIEW_MODEL_ID"),
                            "gold_env": os.environ.get("PR_REVIEW_GOLD"),
                            "peer_env": os.environ.get("PR_REVIEW_PEER_OUTPUT"),
                            "previous_env": os.environ.get("PR_REVIEW_PREVIOUS_OUTPUT"),
                            "pwd_env": os.environ.get("PWD"),
                        }),
                        encoding="utf-8",
                    )
                    """
                ),
                encoding="utf-8",
            )
            command = (
                f"{sys.executable} {reviewer} "
                "--case-dir {case_dir} --output {output}"
            )

            with patch.dict(
                os.environ,
                {
                    "PR_REVIEW_MODEL_ID": "model-from-parent",
                    "PR_REVIEW_GOLD": str(root / "gold.json"),
                    "PR_REVIEW_PEER_OUTPUT": str(root / "peer.json"),
                    "PR_REVIEW_PREVIOUS_OUTPUT": str(root / "previous.json"),
                    "PWD": str(root),
                },
            ):
                result = run_script(
                    "run_blind_eval.py",
                    "--case-dir",
                    str(case_dir),
                    "--output-dir",
                    str(output_dir),
                    "--reviewer-command",
                    command,
                    "--model-id",
                    "hidden-model-name",
                )

            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            manifest = json.loads((output_dir / "run.json").read_text(encoding="utf-8"))
            reviewer_output = json.loads(
                (output_dir / "findings.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["status"], "passed")
            self.assertFalse(manifest["visibility"]["gold_labels_available_to_reviewer"])
            self.assertFalse(manifest["visibility"]["model_identity_available_to_reviewer"])
            self.assertNotIn("gold_path", manifest)
            self.assertNotIn("model_id", reviewer_output)
            self.assertNotEqual(reviewer_output["case_dir"], str(case_dir))
            self.assertIn("review-blind-", reviewer_output["case_dir"])
            self.assertNotEqual(reviewer_output["output_path"], str(output_dir / "findings.json"))
            self.assertIn("review-blind-", reviewer_output["output_path"])
            self.assertEqual(reviewer_output["parent_gold_files"], [])
            self.assertNotIn("gold.yaml", reviewer_output["staged_files"])
            self.assertNotIn("peer.json", reviewer_output["staged_files"])
            self.assertIsNone(reviewer_output["model_env"])
            self.assertIsNone(reviewer_output["gold_env"])
            self.assertIsNone(reviewer_output["peer_env"])
            self.assertIsNone(reviewer_output["previous_env"])
            self.assertIsNone(reviewer_output["pwd_env"])


if __name__ == "__main__":
    unittest.main()
