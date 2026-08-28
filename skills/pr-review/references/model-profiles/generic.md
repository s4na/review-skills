# generic-v1

Status: baseline orchestration profile. This profile is intentionally model-agnostic and is the reference behavior for protocol-v1.

## Strategy

- Use a planner before exploration.
- Run independent explorers by applicable review dimension.
- Pass candidates to a separate validator with evidence requirements.
- Deduplicate by root cause before delivery.
- Re-read the complete current PR after every new head SHA.
- Keep gold labels, peer outputs, and previous review output out of blind evaluation contexts.

## Required metadata

Record the actual model ID, model version, reasoning setting, toolset, prompt hash, protocol version, and skill revision for every run. The profile name alone is not a reproducibility claim.

## Guardrails

- Do not equate more candidate findings with better review quality.
- Do not post a candidate without location, trigger, impact, and evidence.
- Do not treat a failed tool or unverified surface as clean.
- Do not use a previous clean generation to close a new head SHA.
