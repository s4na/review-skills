# Architecture

## Layers

The repository separates four concerns:

1. Review protocol: the stable contract for coverage, evidence, severity, state, and completion.
2. Model profile: model-specific context, orchestration, tool, and output-stabilization choices.
3. Host adapter: repository access, agent launch, state persistence, and comment delivery.
4. Evaluation harness: immutable cases, isolated runs, normalization, adjudication, and metrics.

Only the first layer defines what counts as a valid finding. This prevents a model profile from improving recall by silently lowering the evidence bar.

## Review generations

A review generation is keyed by base SHA and head SHA. A new head creates a new generation. Prior state may be used to classify a finding as fixed or remaining, but it must not replace an independent whole-PR review of the new head.

The review packet should contain:

- current head and base;
- validated actionable findings in priority order;
- fixed and remaining prior findings;
- missed-initial, fix-induced, new-scope, and regression classifications;
- covered surfaces;
- unverified surfaces and failed checks;
- model/profile/run metadata.

## Information flow

Exploration produces candidate findings. Validation reads the candidate and the relevant code, but makes its own decision. Merge-decision sees validated candidates and groups them by root cause. Blind evaluation gives the reviewer only the fixture and protocol; gold labels and peer outputs remain on the scoring side.

## Why not one large prompt?

Whole-PR review needs both broad repository context and focused evidence checks. Keeping the protocol and state explicit makes the workflow inspectable, while profiles can choose suitable chunking and parallelism for each model or host.
