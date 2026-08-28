# review-skills

Reusable, evidence-based pull-request review skills with independent validation and blind evaluation.

## What this provides

- A model-agnostic `pr-review` skill for whole-PR review.
- A versioned review protocol that treats every new PR head as a new review generation.
- Finding and review-state schemas for evidence, severity, confidence, and lifecycle tracking.
- Blind-evaluation helpers that keep gold labels and peer outputs out of the reviewer context.
- Model profiles and host adapters without copying the whole skill for every model.

The workflow intentionally does two things together:

1. It performs a broad first review and batches all validated, actionable findings.
2. After every fix, it reviews the complete current PR again and reports remaining, missed, fix-induced, and regression findings when evidence supports them.

## Repository layout

```text
.codex-plugin/plugin.json  # Codex plugin manifest
skills/pr-review/           # Installable skill and protocol references
evals/                      # Public fixtures, manifests, and blind-eval tools
docs/                       # Maintainer-facing architecture and release notes
tests/                      # Deterministic tests for local tooling
```

## Use the skill

Install the repository as a Codex plugin, then invoke `pr-review` for a full PR review. The skill entrypoint routes to the protocol and only the references needed for the current mode.

The primary modes are:

- Initial review: inspect the current PR head across applicable code and behavior surfaces.
- Post-fix review: re-read the complete current PR, verify prior findings, and classify new findings.
- Blind evaluation: run a reviewer in an isolated context without gold labels or other reviewer outputs.

See [the architecture](docs/architecture.md), [the protocol](skills/pr-review/references/protocol-v1.md), and [the evaluation guide](docs/evaluation.md).

## Local validation

```bash
python3 scripts/validate.py
python3 -m unittest discover -s tests -v
```

## Status

This repository currently contains the protocol and evaluation foundation. Model-specific profiles and additional host adapters should be added only with comparable blind-evaluation results.
