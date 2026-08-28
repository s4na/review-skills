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
                        "case_id": "test-case",
                        "case_revision": "head-1",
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
                            {
                                "finding_id": "f-fixed",
                                "finding_type": "fixed",
                                "head_sha": "head-1",
                                "severity": "high",
                                "confidence": "high",
                                "location": {"path": "service.py", "start_line": 9},
                                "evidence": "old evidence",
                                "trigger": "old trigger",
                                "impact": "old impact",
                                "correction_direction": "old fix",
                                "status": "fixed",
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
                "--case-id",
                "test-case",
                "--case-revision",
                "head-1",
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            metrics = json.loads(result.stdout)["metrics"]
            self.assertEqual(metrics["predictions"], 2)
            self.assertEqual(metrics["ignored_predictions"], 1)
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
                        }),
                        encoding="utf-8",
                    )
                    print(json.dumps({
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
                        "protocol_version": os.environ.get("PR_REVIEW_PROTOCOL_VERSION"),
                        "skill_revision": os.environ.get("PR_REVIEW_SKILL_REVISION"),
                        "model_profile": os.environ.get("PR_REVIEW_MODEL_PROFILE"),
                        "prompt_sha256": os.environ.get("PR_REVIEW_PROMPT_SHA256"),
                        "toolset": os.environ.get("PR_REVIEW_TOOLSET"),
                        "model_settings": os.environ.get("PR_REVIEW_MODEL_SETTINGS_JSON"),
                        "timeout_seconds": os.environ.get("PR_REVIEW_TIMEOUT_SECONDS"),
                    }))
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
                    "--protocol-version",
                    "protocol-v1",
                    "--skill-revision",
                    "skill-rev-1",
                    "--model-profile",
                    "generic-v1",
                    "--prompt-sha256",
                    "a" * 64,
                    "--toolset",
                    "github-readonly-v1",
                    "--model-settings-json",
                    '{"reasoning_effort":"medium"}',
                    "--timeout-seconds",
                    "60",
                )

            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            manifest = json.loads((output_dir / "run.json").read_text(encoding="utf-8"))
            reviewer_output = json.loads((output_dir / "findings.json").read_text(encoding="utf-8"))
            reviewer_probe = json.loads((output_dir / "stdout.log").read_text(encoding="utf-8"))
            self.assertEqual(manifest["status"], "passed")
            self.assertEqual(manifest["model_id"], "hidden-model-name")
            self.assertEqual(manifest["prompt_sha256"], "a" * 64)
            self.assertEqual(manifest["toolset"], "github-readonly-v1")
            self.assertEqual(manifest["model_settings"], {"reasoning_effort": "medium"})
            self.assertEqual(manifest["timeout_seconds"], 60)
            self.assertFalse(manifest["visibility"]["gold_labels_available_to_reviewer"])
            self.assertFalse(manifest["visibility"]["model_identity_available_to_reviewer"])
            self.assertNotIn("gold_path", manifest)
            self.assertEqual(reviewer_output, {"findings": []})
            self.assertNotEqual(reviewer_probe["case_dir"], str(case_dir))
            self.assertIn("review-blind-", reviewer_probe["case_dir"])
            self.assertNotEqual(reviewer_probe["output_path"], str(output_dir / "findings.json"))
            self.assertIn("review-blind-", reviewer_probe["output_path"])
            self.assertEqual(reviewer_probe["parent_gold_files"], [])
            self.assertNotIn("gold.yaml", reviewer_probe["staged_files"])
            self.assertNotIn("peer.json", reviewer_probe["staged_files"])
            self.assertIsNone(reviewer_probe["model_env"])
            self.assertIsNone(reviewer_probe["gold_env"])
            self.assertIsNone(reviewer_probe["peer_env"])
            self.assertIsNone(reviewer_probe["previous_env"])
            self.assertIsNone(reviewer_probe["pwd_env"])
            self.assertEqual(reviewer_probe["protocol_version"], "protocol-v1")
            self.assertEqual(reviewer_probe["skill_revision"], "skill-rev-1")
            self.assertEqual(reviewer_probe["model_profile"], "generic-v1")
            self.assertEqual(reviewer_probe["prompt_sha256"], "a" * 64)
            self.assertEqual(reviewer_probe["toolset"], "github-readonly-v1")
            self.assertEqual(
                json.loads(reviewer_probe["model_settings"]),
                {"reasoning_effort": "medium"},
            )
            self.assertEqual(reviewer_probe["timeout_seconds"], "60")

    def test_score_uses_order_independent_maximum_matching(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            gold_path = root / "gold.json"
            gold_path.write_text(
                json.dumps(
                    {
                        "case_id": "matching-case",
                        "case_revision": "matching-head",
                        "defects": [
                            {
                                "defect_id": "defect-10",
                                "severity": "high",
                                "location": {"path": "service.py", "start_line": 10},
                            },
                            {
                                "defect_id": "defect-14",
                                "severity": "high",
                                "location": {"path": "service.py", "start_line": 14},
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )

            def finding(finding_id: str, line: int) -> dict[str, object]:
                return {
                    "finding_id": finding_id,
                    "finding_type": "missed-initial",
                    "head_sha": "matching-head",
                    "severity": "high",
                    "confidence": "high",
                    "location": {"path": "service.py", "start_line": line},
                    "evidence": "evidence",
                    "trigger": "trigger",
                    "impact": "impact",
                    "correction_direction": "fix",
                    "status": "missed-initial",
                }

            for suffix, predictions in {
                "forward": [finding("prediction-12", 12), finding("prediction-9", 9)],
                "reverse": [finding("prediction-9", 9), finding("prediction-12", 12)],
            }.items():
                predictions_path = root / f"predictions-{suffix}.json"
                predictions_path.write_text(
                    json.dumps({"findings": predictions}),
                    encoding="utf-8",
                )
                result = run_script(
                    "score_findings.py",
                    "--gold",
                    str(gold_path),
                    "--predictions",
                    str(predictions_path),
                    "--case-id",
                    "matching-case",
                    "--case-revision",
                    "matching-head",
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                payload = json.loads(result.stdout)
                self.assertEqual(payload["metrics"]["true_positives"], 2)
                self.assertEqual(
                    {
                        (match["finding_id"], match["defect_id"])
                        for match in payload["matches"]
                    },
                    {
                        ("prediction-9", "defect-10"),
                        ("prediction-12", "defect-14"),
                    },
                )

            clean_predictions_path = root / "predictions-clean.json"
            clean_prediction = finding("fixed-finding", 12)
            clean_prediction["finding_type"] = "fixed"
            clean_prediction["status"] = "fixed"
            clean_predictions_path.write_text(
                json.dumps({"findings": [clean_prediction]}),
                encoding="utf-8",
            )
            clean_gold_path = root / "gold-clean.json"
            clean_gold_path.write_text(
                json.dumps(
                    {
                        "case_id": "clean-matching-case",
                        "case_revision": "matching-head",
                        "defects": [],
                    }
                ),
                encoding="utf-8",
            )
            clean_result = run_script(
                "score_findings.py",
                "--gold",
                str(clean_gold_path),
                "--predictions",
                str(clean_predictions_path),
                "--case-id",
                "clean-matching-case",
                "--case-revision",
                "matching-head",
            )
            self.assertEqual(clean_result.returncode, 0, clean_result.stderr)
            clean_metrics = json.loads(clean_result.stdout)["metrics"]
            self.assertEqual(clean_metrics["predictions"], 0)
            self.assertEqual(clean_metrics["ignored_predictions"], 1)
            self.assertEqual(clean_metrics["recall"], 1.0)

    def test_normalize_findings_rejects_duplicate_related_ids_after_trimming(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "raw.json"
            input_path.write_text(
                json.dumps(
                    {
                        "findings": [
                            {
                                "finding_id": "f-1",
                                "finding_type": "initial",
                                "head_sha": "head-1",
                                "severity": "medium",
                                "confidence": "high",
                                "location": {"path": "service.py", "start_line": 1},
                                "evidence": "evidence",
                                "trigger": "trigger",
                                "impact": "impact",
                                "correction_direction": "fix",
                                "status": "validated",
                                "related_finding_ids": ["f-2", " f-2 "],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            result = run_script("normalize_findings.py", str(input_path))

            self.assertEqual(result.returncode, 2)
            self.assertIn("related_finding_ids", result.stderr)

    def test_normalize_findings_rejects_duplicate_ids_and_traversing_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def finding(finding_id: str, path: str) -> dict[str, object]:
                return {
                    "finding_id": finding_id,
                    "finding_type": "initial",
                    "head_sha": "head-1",
                    "severity": "medium",
                    "confidence": "high",
                    "location": {"path": path, "start_line": 1},
                    "evidence": "evidence",
                    "trigger": "trigger",
                    "impact": "impact",
                    "correction_direction": "fix",
                    "status": "validated",
                }

            duplicate_path = root / "duplicate.json"
            duplicate_path.write_text(
                json.dumps({"findings": [finding("f-1", "service.py"), finding("f-1", "other.py")]}),
                encoding="utf-8",
            )
            duplicate_result = run_script("normalize_findings.py", str(duplicate_path))
            self.assertEqual(duplicate_result.returncode, 2)
            self.assertIn("finding IDs must be unique", duplicate_result.stderr)

            traversal_path = root / "traversal.json"
            traversal_path.write_text(
                json.dumps({"findings": [finding("f-2", "src/../../service.py")]}),
                encoding="utf-8",
            )
            traversal_result = run_script("normalize_findings.py", str(traversal_path))
            self.assertEqual(traversal_result.returncode, 2)
            self.assertIn("repository-relative", traversal_result.stderr)

    def test_blind_runner_rejects_nested_sensitive_manifest_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            case_dir = root / "case"
            output_dir = root / "output"
            case_dir.mkdir()
            (case_dir / "case.json").write_text(
                json.dumps(
                    {
                        "case_id": "nested-sensitive",
                        "head_sha": "fixture-head",
                        "metadata": {"gold_labels": ["hidden"]},
                        "files": ["input.txt"],
                    }
                ),
                encoding="utf-8",
            )
            (case_dir / "input.txt").write_text("input", encoding="utf-8")
            command = (
                f"{sys.executable} -c "
                "'from pathlib import Path; Path(\"{output}\").write_text(\"{}\")' "
                "--case-dir {case_dir} --output {output}"
            )

            result = run_script(
                "run_blind_eval.py",
                "--case-dir",
                str(case_dir),
                "--output-dir",
                str(output_dir),
                "--reviewer-command",
                command,
                "--protocol-version",
                "protocol-v1",
                "--skill-revision",
                "skill-rev-1",
                "--model-profile",
                "generic-v1",
                "--model-id",
                "model-1",
                "--prompt-sha256",
                "a" * 64,
                "--toolset",
                "toolset-v1",
                "--model-settings-json",
                "{}",
                "--timeout-seconds",
                "60",
            )

            self.assertEqual(result.returncode, 2)
            self.assertIn("forbidden blind-evaluation fields", result.stderr)
            self.assertFalse(output_dir.exists())

    def test_blind_runner_does_not_mark_invalid_output_as_passed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            case_dir = root / "case"
            output_dir = root / "output"
            case_dir.mkdir()
            (case_dir / "case.json").write_text(
                json.dumps(
                    {
                        "case_id": "invalid-output",
                        "head_sha": "fixture-head",
                        "files": ["input.txt"],
                    }
                ),
                encoding="utf-8",
            )
            (case_dir / "input.txt").write_text("input", encoding="utf-8")
            reviewer = root / "reviewer.py"
            reviewer.write_text(
                "from pathlib import Path\n"
                "import sys\n"
                "Path(sys.argv[sys.argv.index('--output') + 1]).write_text('{}')\n",
                encoding="utf-8",
            )
            command = (
                f"{sys.executable} {reviewer} "
                "--case-dir {case_dir} --output {output}"
            )

            result = run_script(
                "run_blind_eval.py",
                "--case-dir",
                str(case_dir),
                "--output-dir",
                str(output_dir),
                "--reviewer-command",
                command,
                "--protocol-version",
                "protocol-v1",
                "--skill-revision",
                "skill-rev-1",
                "--model-profile",
                "generic-v1",
                "--model-id",
                "model-1",
                "--prompt-sha256",
                "a" * 64,
                "--toolset",
                "toolset-v1",
                "--model-settings-json",
                "{}",
                "--timeout-seconds",
                "60",
            )

            self.assertEqual(result.returncode, 1)
            manifest = json.loads((output_dir / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["status"], "failed")
            self.assertIn("reviewer output is invalid", manifest["error"])
            self.assertFalse((output_dir / "findings.json").exists())

    def test_blind_runner_rejects_output_for_a_different_case_revision(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            case_dir = root / "case"
            output_dir = root / "output"
            case_dir.mkdir()
            (case_dir / "case.json").write_text(
                json.dumps(
                    {
                        "case_id": "wrong-revision-output",
                        "head_sha": "fixture-head",
                        "files": ["input.txt"],
                    }
                ),
                encoding="utf-8",
            )
            (case_dir / "input.txt").write_text("input", encoding="utf-8")
            reviewer = root / "reviewer.py"
            reviewer.write_text(
                "import json\n"
                "import sys\n"
                "from pathlib import Path\n"
                "Path(sys.argv[sys.argv.index('--output') + 1]).write_text(\n"
                "    json.dumps({'findings': [{\n"
                "        'finding_id': 'stale', 'finding_type': 'initial',\n"
                "        'head_sha': 'stale-head', 'severity': 'high',\n"
                "        'confidence': 'high', 'location': {'path': 'input.txt', 'start_line': 1},\n"
                "        'evidence': 'evidence', 'trigger': 'trigger', 'impact': 'impact',\n"
                "        'correction_direction': 'fix', 'status': 'validated'\n"
                "    }]}), encoding='utf-8')\n",
                encoding="utf-8",
            )
            command = (
                f"{sys.executable} {reviewer} "
                "--case-dir {case_dir} --output {output}"
            )

            result = run_script(
                "run_blind_eval.py",
                "--case-dir",
                str(case_dir),
                "--output-dir",
                str(output_dir),
                "--reviewer-command",
                command,
                "--protocol-version",
                "protocol-v1",
                "--skill-revision",
                "skill-rev-1",
                "--model-profile",
                "generic-v1",
                "--model-id",
                "model-1",
                "--prompt-sha256",
                "a" * 64,
                "--toolset",
                "toolset-v1",
                "--model-settings-json",
                "{}",
                "--timeout-seconds",
                "60",
            )

            self.assertEqual(result.returncode, 1)
            manifest = json.loads((output_dir / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["status"], "failed")
            self.assertIn("does not match case revision", manifest["error"])
            self.assertFalse((output_dir / "findings.json").exists())


if __name__ == "__main__":
    unittest.main()
