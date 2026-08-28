# Model profile template

Copy this file only when adding a model profile that has been evaluated.

## Identity

- profile: provider-model-vprofile-version
- protocol: protocol-v1
- model ID: exact model identifier
- evaluated at: UTC timestamp

## Runtime

- reasoning setting:
- sampling/repetition setting:
- context window:
- tools:
- sub-agent roles:
- maximum parallel workers:

## Model-specific adaptations

Describe only context, orchestration, tool, or output-stabilization adaptations. Do not redefine severity, evidence, or completion rules here.

## Evaluation

Link a reproducible manifest and report:

- initial actionable recall;
- precision and false-positive rate;
- signal-to-noise ratio;
- missed-initial, fix-induced, and regression detection;
- post-fix late-finding rate;
- finding stability;
- time, token, and cost;
- human adjudicator usefulness.

## Known limitations

List observed limitations and the fixture or private holdout that demonstrates each one.
