# GitHub host adapter

The GitHub adapter is responsible for transport, not review correctness.

## Inputs

Fetch and pin:

- repository and pull-request identity;
- base and head SHAs;
- complete diff and commits;
- PR body, linked issues, existing reviews, comments, and unresolved threads;
- CI checks and relevant logs;
- repository instructions and related code.

## Delivery rules

- Associate every review result with the exact current head SHA.
- Prefer inline comments when a finding has an accurate changed-line location.
- Use a top-level summary for cross-file or unanchored findings.
- Post one grouped packet for the current review generation.
- Do not duplicate an existing finding.
- Do not resolve review threads automatically.
- After a new push, start a new review generation and inspect all review surfaces again.

Transport failures, missing permissions, or unavailable checks are recorded as limitations; they are not evidence that the PR is clean.
