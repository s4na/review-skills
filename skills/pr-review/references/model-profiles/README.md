# Model profiles

Model profiles are orchestration presets, not alternate review contracts.

Each profile should document:

- profile identifier and profile version;
- tested model identifier and date;
- reasoning or sampling settings;
- context selection and chunking strategy;
- sub-agent roles and parallelism;
- available tools;
- known failure modes;
- blind-evaluation results against a named protocol version.

A profile must not relax the Finding evidence gate, severity definitions, or full-current-PR post-fix review rule. If a model needs a different prompt or context strategy, add or update the profile and rerun the same evaluation matrix.

## Current profiles

- generic-v1: conservative model-agnostic baseline, documented in generic.md.
- template: checklist for adding a tested model-specific profile, documented in template.md.
