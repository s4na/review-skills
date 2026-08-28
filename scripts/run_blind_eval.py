#!/usr/bin/env python3
"""Run one reviewer without exposing gold labels or peer findings."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from normalize_findings import load_normalized


RESERVED_INPUT_NAMES = {
    "answer-key.json",
    "gold.json",
    "gold.yaml",
    "gold.yml",
    "gold_labels.json",
    "labels.json",
    "peer.json",
    "previous-findings.json",
}
SENSITIVE_MANIFEST_KEYS = {
    "gold",
    "gold_labels",
    "gold_path",
    "labels",
    "model_id",
    "model_name",
    "peer_findings",
    "previous_findings",
}


def _sensitive_manifest_paths(value: Any, path: str = "$") -> list[str]:
    paths: list[str] = []
    if isinstance(value, dict):
        for key, nested in value.items():
            key_path = f"{path}.{key}"
            if isinstance(key, str) and key.lower() in SENSITIVE_MANIFEST_KEYS:
                paths.append(key_path)
            paths.extend(_sensitive_manifest_paths(nested, key_path))
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            paths.extend(_sensitive_manifest_paths(nested, f"{path}[{index}]"))
    return paths


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_case_manifest(case_dir: Path) -> tuple[dict[str, Any], list[str]]:
    case_manifest = case_dir / "case.json"
    if not case_manifest.exists():
        raise ValueError(f"case manifest does not exist: {case_manifest}")
    try:
        data = json.loads(case_manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid case manifest: {case_manifest}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"case manifest must be an object: {case_manifest}")

    forbidden_paths = _sensitive_manifest_paths(data)
    if forbidden_paths:
        raise ValueError(
            "case manifest contains forbidden blind-evaluation fields: "
            + ", ".join(forbidden_paths)
        )

    files = data.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("case manifest must declare a non-empty files list")

    normalized_files: list[str] = []
    for raw_file in files:
        if not isinstance(raw_file, str) or not raw_file.strip():
            raise ValueError("case manifest files must contain non-empty strings")
        normalized_name = raw_file.strip().replace("\\", "/")
        relative = Path(normalized_name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"case file path must be relative: {raw_file}")
        if relative.name.lower() in RESERVED_INPUT_NAMES:
            raise ValueError(f"case file name is reserved for hidden data: {raw_file}")
        if normalized_name not in normalized_files:
            normalized_files.append(normalized_name)

    return data, normalized_files


def _load_case_id(case_dir: Path) -> str:
    data, _ = _load_case_manifest(case_dir)
    case_id = data.get("case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError(f"case manifest has no non-empty case_id: {case_dir / 'case.json'}")
    return case_id.strip()


def _case_revision(case_dir: Path) -> str | None:
    data, _ = _load_case_manifest(case_dir)
    revision = data.get("head_sha") or data.get("revision")
    return revision if isinstance(revision, str) and revision.strip() else None


def _stage_case(case_dir: Path, staged_case_dir: Path) -> None:
    _, file_names = _load_case_manifest(case_dir)
    staged_case_dir.mkdir(parents=True, exist_ok=True)

    sources = ["case.json", *file_names]
    for relative_name in sources:
        relative = Path(relative_name)
        source = case_dir / relative
        cursor = case_dir
        for part in relative.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise ValueError(f"symlinks are not allowed in case inputs: {source}")
        if not source.is_file():
            raise ValueError(f"declared case input does not exist: {source}")
        destination = staged_case_dir / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def _command(template: str, case_dir: Path, output_path: Path) -> list[str]:
    tokens = shlex.split(template)
    if not tokens:
        raise ValueError("reviewer command must not be empty")
    if not any("{case_dir}" in token for token in tokens):
        raise ValueError("reviewer command must contain the {case_dir} placeholder")
    if not any("{output}" in token for token in tokens):
        raise ValueError("reviewer command must contain the {output} placeholder")
    return [
        token.replace("{case_dir}", str(case_dir)).replace("{output}", str(output_path))
        for token in tokens
    ]


def _run_reviewer(
    command: list[str],
    cwd: Path,
    environment: dict[str, str],
    timeout_seconds: int,
) -> tuple[int, str, str]:
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=os.name == "posix",
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired as exc:
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            process.kill()
        stdout, stderr = process.communicate()
        raise subprocess.TimeoutExpired(
            command,
            timeout_seconds,
            output=stdout or _text_output(exc.stdout),
            stderr=stderr or _text_output(exc.stderr),
        ) from exc
    return process.returncode, stdout, stderr


def _write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _write_normalized_findings(path: Path, findings: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(findings, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _text_output(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _required_text(value: str | None, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be non-empty")
    return value.strip()


def _sha256(value: str | None, field: str) -> str:
    normalized = _required_text(value, field).lower()
    if re.fullmatch(r"[0-9a-f]{64}", normalized) is None:
        raise ValueError(f"{field} must be a 64-character lowercase hexadecimal SHA-256")
    return normalized


def _json_object(value: str | None, field: str) -> dict[str, Any]:
    raw = _required_text(value, field)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{field} must be valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"{field} must encode a JSON object")
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--reviewer-command", required=True)
    parser.add_argument("--protocol-version", required=True)
    parser.add_argument("--skill-revision", required=True)
    parser.add_argument("--model-profile", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--prompt-sha256", required=True)
    parser.add_argument("--toolset", required=True)
    parser.add_argument("--model-settings-json", required=True)
    parser.add_argument("--timeout-seconds", required=True, type=int)
    parser.add_argument("--run-id")
    args = parser.parse_args()

    case_dir = args.case_dir.resolve()
    output_dir = args.output_dir.resolve()
    if not case_dir.is_dir():
        print(f"run_blind_eval: case directory does not exist: {case_dir}", file=sys.stderr)
        return 2
    if args.timeout_seconds <= 0:
        print("run_blind_eval: timeout must be positive", file=sys.stderr)
        return 2
    if output_dir == case_dir or case_dir in output_dir.parents:
        print(
            "run_blind_eval: output directory must be outside the case directory",
            file=sys.stderr,
        )
        return 2

    try:
        case_id = _load_case_id(case_dir)
        case_revision = _case_revision(case_dir)
        if case_revision is None:
            raise ValueError("case manifest must include a non-empty head_sha or revision")
        protocol_version = _required_text(args.protocol_version, "protocol version")
        skill_revision = _required_text(args.skill_revision, "skill revision")
        model_profile = _required_text(args.model_profile, "model profile")
        model_id = _required_text(args.model_id, "model id")
        prompt_sha256 = _sha256(args.prompt_sha256, "prompt sha256")
        toolset = _required_text(args.toolset, "toolset")
        model_settings = _json_object(args.model_settings_json, "model settings JSON")
    except (OSError, ValueError) as exc:
        print(f"run_blind_eval: {exc}", file=sys.stderr)
        return 2

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "findings.json"
    manifest_path = output_dir / "run.json"
    stdout_path = output_dir / "stdout.log"
    stderr_path = output_dir / "stderr.log"
    if any(path.exists() for path in (output_path, manifest_path, stdout_path, stderr_path)):
        print(
            "run_blind_eval: output directory already contains this run's artifacts",
            file=sys.stderr,
        )
        return 2

    run_id = args.run_id or f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"
    command_template_hash = hashlib.sha256(
        args.reviewer_command.encode("utf-8")
    ).hexdigest()
    manifest: dict[str, Any] = {
        "run_id": run_id,
        "case_id": case_id,
        "case_revision": case_revision,
        "protocol_version": protocol_version,
        "skill_revision": skill_revision,
        "model_profile": model_profile,
        "model_id": model_id,
        "prompt_sha256": prompt_sha256,
        "toolset": toolset,
        "model_settings": model_settings,
        "timeout_seconds": args.timeout_seconds,
        "evaluator_mode": "blind",
        "started_at": _now(),
        "completed_at": None,
        "status": "running",
        "visibility": {
            "gold_labels_available_to_reviewer": False,
            "peer_findings_available_to_reviewer": False,
            "model_identity_available_to_reviewer": False,
        },
        "output_path": str(output_path),
        "reviewer_command_sha256": command_template_hash,
    }
    _write_manifest(manifest_path, manifest)

    environment = {
        key: value
        for key, value in os.environ.items()
        if key in {"PATH", "LANG", "LC_ALL", "SystemRoot"}
    }
    environment["PR_REVIEW_BLIND"] = "1"
    environment["PR_REVIEW_PROTOCOL_VERSION"] = protocol_version
    environment["PR_REVIEW_SKILL_REVISION"] = skill_revision
    environment["PR_REVIEW_MODEL_PROFILE"] = model_profile
    environment["PR_REVIEW_PROMPT_SHA256"] = prompt_sha256
    environment["PR_REVIEW_TOOLSET"] = toolset
    environment["PR_REVIEW_MODEL_SETTINGS_JSON"] = json.dumps(
        model_settings,
        ensure_ascii=False,
        sort_keys=True,
    )
    environment["PR_REVIEW_TIMEOUT_SECONDS"] = str(args.timeout_seconds)
    started = time.monotonic()
    stdout = ""
    stderr = ""
    returncode: int | None = None
    artifact_error: str | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="review-blind-") as staging_root:
            staged_case_dir = Path(staging_root) / "case"
            staged_output_dir = Path(staging_root) / "output"
            staged_output_path = staged_output_dir / "findings.json"
            _stage_case(case_dir, staged_case_dir)
            staged_output_dir.mkdir()
            environment["PR_REVIEW_CASE_DIR"] = str(staged_case_dir)
            environment["PR_REVIEW_OUTPUT"] = str(staged_output_path)
            command = _command(
                args.reviewer_command,
                staged_case_dir,
                staged_output_path,
            )
            returncode, stdout, stderr = _run_reviewer(
                command,
                staged_case_dir,
                environment,
                args.timeout_seconds,
            )
            if returncode == 0 and staged_output_path.exists():
                try:
                    normalized = load_normalized(staged_output_path)
                except ValueError as exc:
                    artifact_error = f"reviewer output is invalid: {exc}"
                else:
                    mismatched = [
                        finding["finding_id"]
                        for finding in normalized["findings"]
                        if finding["head_sha"] != case_revision
                    ]
                    if mismatched:
                        artifact_error = (
                            "reviewer output head_sha does not match case revision: "
                            + ", ".join(mismatched)
                        )
                    else:
                        _write_normalized_findings(output_path, normalized)
            elif returncode == 0:
                artifact_error = "reviewer did not create the requested output"
        stdout_path.write_text(stdout, encoding="utf-8")
        stderr_path.write_text(stderr, encoding="utf-8")
        manifest["status"] = "passed" if returncode == 0 and artifact_error is None else "failed"
        if returncode != 0:
            manifest["error"] = f"reviewer exited with code {returncode}"
        elif artifact_error is not None:
            manifest["error"] = artifact_error
    except subprocess.TimeoutExpired as exc:
        stdout_path.write_text(_text_output(exc.stdout), encoding="utf-8")
        stderr_path.write_text(_text_output(exc.stderr), encoding="utf-8")
        manifest["status"] = "timed-out"
        manifest["error"] = f"reviewer exceeded {args.timeout_seconds} seconds"
    except (OSError, ValueError) as exc:
        stdout_path.write_text(stdout, encoding="utf-8")
        stderr_path.write_text(stderr, encoding="utf-8")
        manifest["status"] = "failed"
        manifest["error"] = str(exc)

    manifest["completed_at"] = _now()
    manifest["duration_seconds"] = round(time.monotonic() - started, 3)
    _write_manifest(manifest_path, manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if manifest["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
