# Blind evaluation protocol

## Purpose

Measure review quality without allowing the reviewer to optimize against the answer key, another reviewer, or the identity of the comparison model.

## Isolation boundary

The reviewer process receives only:

- the fixture input;
- the review protocol and selected profile;
- repository instructions and executable checks intentionally included in the fixture;
- an output path for normalized findings.

The reviewer process must not receive:

- gold defects or labels;
- another agent's findings;
- a previous review result;
- the comparison model name;
- hidden holdout paths;
- an evaluator's suspected defect description.

Use a fresh context and an isolated temporary staging directory for each run. The runner copies only the case input into the staging directory and gives the reviewer a staging-only output path; it copies the output back after the reviewer exits. This prevents the reviewer from reaching sibling gold files or peer artifacts by walking parent directories. The scoring side may read gold labels, but never passes them into the reviewer command. The scorer must receive the expected case ID and immutable case revision and reject gold or prediction artifacts with a mismatched identity.

This runner is an evaluation harness, not an OS security sandbox. It protects the normal information flow for a cooperative reviewer and minimizes inherited environment/path exposure. A reviewer treated as actively malicious must run inside a container or VM with no repository mount, credentials, network access, or process inspection; that sandbox is a host responsibility.

## Run metadata

Store a run manifest containing:

- run ID and case ID;
- fixture commit or immutable case revision;
- protocol version;
- skill revision;
- model profile and exact model ID;
- prompt hash and toolset;
- start/end timestamps and timeout;
- reviewer exit status;
- output artifact path;
- visibility flags proving that labels and peer outputs were unavailable.

Do not store proprietary source, credentials, or hidden labels in the public repository.

Fixture code is untrusted. Do not execute the fixture's test command unless the host explicitly permits it inside an isolated, timeout-limited environment without credentials or unnecessary network access. Static inspection is the default.

## Experimental tracks

1. Initial blind review: review a seeded or realistic PR from its current state.
2. Independent blind review: run another reviewer in a clean context on the same immutable case without seeing the first output.
3. Post-fix blind review: review the fixed current PR without receiving the earlier finding list.
4. Adjudication: normalize outputs and compare them to gold labels outside the reviewer context.

Repeat each case enough times to estimate nondeterminism. Keep the case, protocol, skill revision, model profile, tools, and run settings fixed when comparing variants.

## Scoring

At minimum report:

- actionable finding precision, recall, and F1 (non-actionable lifecycle records are excluded);
- critical/high defect recall;
- false-positive rate and signal-to-noise ratio;
- missed-initial, fix-induced, and regression detection;
- duplicate finding rate;
- post-fix late-finding rate;
- review rounds, latency, tokens, and cost;
- human adjudicator usefulness.

Do not use raw finding count as the quality metric. A change is an improvement only when recall gains do not create unacceptable precision, signal-to-noise, review-round, or cost regressions.

## Public and private sets

Public seeded cases are for reproducible regression tests. Private holdouts are for unbiased release decisions and should remain outside this repository. Keep the public runner compatible with both.
