#!/usr/bin/env python3
"""Run one reviewer without exposing gold labels or peer findings."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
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

    forbidden_keys = sorted(SENSITIVE_MANIFEST_KEYS.intersection(data))
    if forbidden_keys:
        raise ValueError(
            "case manifest contains forbidden blind-evaluation fields: "
            + ", ".join(forbidden_keys)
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


def _text_output(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--reviewer-command", required=True)
    parser.add_argument("--protocol-version", default="protocol-v1")
    parser.add_argument("--skill-revision", default="working-tree")
    parser.add_argument("--model-profile", default="unknown")
    parser.add_argument("--model-id")
    parser.add_argument("--timeout-seconds", type=int, default=600)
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
        "protocol_version": args.protocol_version,
        "skill_revision": args.skill_revision,
        "model_profile": args.model_profile,
        "model_id": args.model_id,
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
    started = time.monotonic()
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
            if staged_output_path.exists():
                shutil.copy2(staged_output_path, output_path)
        stdout_path.write_text(stdout, encoding="utf-8")
        stderr_path.write_text(stderr, encoding="utf-8")
        manifest["status"] = "passed" if returncode == 0 and output_path.exists() else "failed"
        if returncode != 0:
            manifest["error"] = f"reviewer exited with code {returncode}"
        elif not output_path.exists():
            manifest["error"] = "reviewer did not create the requested output"
    except subprocess.TimeoutExpired as exc:
        stdout_path.write_text(_text_output(exc.stdout), encoding="utf-8")
        stderr_path.write_text(_text_output(exc.stderr), encoding="utf-8")
        manifest["status"] = "timed-out"
        manifest["error"] = f"reviewer exceeded {args.timeout_seconds} seconds"
    except (OSError, ValueError) as exc:
        manifest["status"] = "failed"
        manifest["error"] = str(exc)

    manifest["completed_at"] = _now()
    manifest["duration_seconds"] = round(time.monotonic() - started, 3)
    _write_manifest(manifest_path, manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if manifest["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
