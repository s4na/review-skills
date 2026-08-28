# Versioning

## Independent version axes

| Axis | Example | Meaning |
| --- | --- | --- |
| Package | v0.1.0 | Distribution and compatibility of this repository |
| Protocol | protocol-v1 | Review semantics and state/schema contract |
| Model profile | generic-v1 | Orchestration preset and its own tested revision |
| Host adapter | github-v1 | Repository and delivery integration contract |

Use SemVer tags for package releases. A protocol-breaking change requires a new protocol major version and an explicit migration note. A model profile update requires a reproducible evaluation manifest; it does not require copying the protocol.

## Compatibility rule

The protocol owns Finding requirements, severity, evidence, lifecycle, and completion. Model profiles and host adapters must remain compatible with those requirements. If an adapter cannot provide a required input, it must record the limitation rather than claim a clean review.

## Reproducibility

Every evaluation result records:

- protocol version;
- skill revision;
- model profile and exact model ID;
- prompt hash;
- tools and relevant settings;
- immutable case revision;
- run ID and timestamps.

Avoid an unpinned latest alias when comparing results. Use an explicit release tag or commit for CI and production workflows.
