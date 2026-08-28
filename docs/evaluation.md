# Evaluation guide

The public smoke suite is intentionally small. Its purpose is to verify the runner, normalizer, scorer, and visibility boundary—not to claim production-level review quality.

## Run a reviewer blindly

The reviewer command must contain both placeholders:

~~~bash
python3 scripts/run_blind_eval.py \
  --case-dir evals/cases/public/seeded/authz-missing-check \
  --output-dir .artifacts/seeded-authz \
  --reviewer-command 'your-reviewer --case-dir {case_dir} --output {output}' \
  --protocol-version protocol-v1 \
  --skill-revision working-tree \
  --model-profile generic-v1 \
  --model-id example-model-1 \
  --prompt-sha256 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef \
  --toolset github-readonly-v1 \
  --model-settings-json '{"reasoning_effort":"medium"}' \
  --timeout-seconds 600
~~~

The reviewer executable must be available on `PATH` or be specified by an absolute path. The runner passes the case directory and output path plus the selected protocol, skill revision, model profile, prompt hash, toolset, model settings, and timeout as `PR_REVIEW_*` environment values. It does not pass a gold path, peer output, or model identity to the reviewer. The gold file is supplied later to the scorer together with the expected case identity:

~~~bash
python3 scripts/score_findings.py \
  --gold evals/gold/public/seeded/authz-missing-check/gold.json \
  --predictions .artifacts/seeded-authz/findings.json \
  --case-id seeded-authz-missing-check \
  --case-revision fixture-head-sha
~~~

The runner provides staging and environment minimization for the normal cooperative-reviewer threat model. It is not an OS sandbox; use a container or VM with no credentials, network, repository mount, or process inspection when the reviewer may be actively malicious.

## Release evaluation

For a model or protocol change:

1. pin the same fixture revision and evaluation manifest;
2. run every case in a fresh context;
3. repeat cases to estimate nondeterminism;
4. run an independent reviewer without the first output;
5. score normalized outputs outside the reviewer context;
6. compare recall, precision, signal-to-noise, late findings, regression detection, rounds, latency, and cost;
7. keep private holdout results separate from public fixtures.

Do not accept a change because it emits more findings. Require evidence that actionable recall improved without an unacceptable signal-to-noise or review-churn regression.
