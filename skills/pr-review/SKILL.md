---
name: pr-review
description: "Review pull requests across the complete current state, validate findings independently, and batch evidence-backed comments. Use for initial PR reviews, post-fix re-reviews, or blind evaluation of review quality."
---

# PR Review

Use this skill when the requested outcome is a reliable pull-request review, including a review after new commits. Read protocol-v1.md first; read the other references only when their mode is needed. Use references/schemas/review-packet.schema.json for the emitted review packet.

## Non-negotiable behavior

- Pin the base SHA and current head SHA before reviewing.
- Review the complete current PR state, including related callers, data flow, contracts, tests, configuration, and operational impact. Do not treat the changed hunks as the whole system.
- After fixes, re-review the complete current PR again. A delta-only check is insufficient.
- Report every evidence-backed actionable problem, including missed-initial, fix-induced, remaining, new-scope, and regression findings.
- Do not turn an unsupported suspicion, style preference, or duplicate into a review comment.
- Keep discovery and validation independent. An agent must not be the sole approver of its own finding.
- Batch validated findings for the same review generation, and record coverage and unverified areas.

## Modes

- Initial review: establish a coverage plan, run independent exploration, validate candidates, deduplicate findings, and prepare one actionable review.
- Post-fix review: create a new review generation for the new head SHA, verify old findings, then inspect the whole current PR for remaining and newly introduced problems.
- Blind evaluation: run the review in a clean context without gold labels, peer findings, prior review output, or comparison-model identity. Read references/evaluation.md.

## Finding gate

Every comment candidate must contain a severity, confidence, location, evidence, trigger, impact, and correction direction. Use references/schemas/finding.schema.json as the contract. If the evidence is insufficient, keep the item as an unreported candidate or discard it; never inflate the comment count.

Use a validated or post-fix finding status for a comment candidate. Record rejected, blocked, and unverified work in the review packet rather than presenting it as a clean result.

## Model and host variants

Keep correctness rules in the protocol. Model profiles may change context selection, orchestration, tool use, and output stabilization. Host adapters may change repository access, agent launching, state persistence, and comment delivery. Read the relevant profile or adapter instead of copying the whole skill.

## Completion

Declare the current review generation complete only after the complete current PR has no actionable evidence-backed findings and required validation is complete. A previous clean review does not complete a later head SHA.
