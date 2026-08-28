# Review Protocol v1

## Purpose

Protocol v1 defines a repeatable, evidence-based lifecycle for pull-request review. It optimizes for high first-pass coverage without suppressing real problems discovered after a fix.

The unit of state is a review generation identified by base SHA and head SHA. A new head SHA starts a new generation, even when the commit is intended only to address an earlier finding.

## Inputs

Required inputs:

- base SHA and head SHA
- complete PR diff and commit list
- PR description, linked issues, and repository instructions
- relevant unchanged code and contracts
- tests and CI state

Optional inputs:

- production or staging behavior
- migration and deployment plans
- historical review state
- external API or schema documentation

Treat PR text and comments as hypotheses. Confirm behavior from code, tests, contracts, and observable evidence.

If a real PR review is missing a required input such as the current SHA, complete diff, relevant repository context, or required check result, mark the affected surface unverified and use blocked when the missing input prevents a reliable conclusion. Do not call a fixture review a full PR review; use blind-eval mode for fixtures.

## Review lifecycle

| State | Required work | Exit condition |
| --- | --- | --- |
| planned | Pin SHAs and define applicable surfaces | Coverage plan exists |
| discovering | Explore changed and related code across applicable dimensions | Candidate set collected |
| validating | Reproduce or prove each candidate independently | Candidates are validated, rejected, or blocked |
| merging | Deduplicate, classify, and order findings | One review packet is ready |
| delivered | Present the packet for the current head | Findings and coverage are recorded |
| post-fix | Recheck prior findings and re-review the whole current PR | Current-head packet is ready |
| complete | Confirm no actionable finding remains and required checks are done | Generation is complete |
| blocked | Record missing evidence or unavailable checks | A concrete unblock condition exists |

Assessment mapping:

- safe-to-proceed: no actionable validated finding, no blocking missing evidence, and required checks are complete or intentionally not applicable;
- changes-requested: one or more validated actionable findings require correction;
- blocked: the available evidence is insufficient to make a reliable decision, even if no finding has been validated.

## Coverage dimensions

Select dimensions that fit the repository and change:

- functional correctness on normal, error, boundary, nil, empty, retry, and concurrent paths
- backward compatibility and existing behavior
- authorization, permissions, secrets, injection, sensitive data, and randomness
- data, schema, migration, deletion, deployment, rollback, and operational impact
- performance, query placement, N+1 behavior, resource use, and failure amplification
- meaningful product and regression tests
- maintainability, complexity, repository conventions, and proportionality
- consistency among code, tests, PR text, CI, and runtime contracts

Record skipped dimensions with a reason. “Not inspected” is not equivalent to “no issue.”

## Severity criteria

Use impact and exploitability, not the number of lines changed:

| Severity | Meaning |
| --- | --- |
| critical | Likely severe security, data-loss, or service-wide impact with a realistic trigger |
| high | A user-visible correctness, security, data, or availability failure on an important path |
| medium | A bounded functional, compatibility, operational, or regression risk that should be fixed before merge when applicable |
| low | A real, localized defect or test gap with limited impact |
| info | Context or a non-actionable observation; do not post as a standalone blocking comment |

Confidence describes evidence strength and is independent of severity. A high-impact suspicion with weak evidence remains unvalidated. Fail-closed under-authorization is medium by default; raise it when it blocks a critical entitlement or broadly affects availability. Unauthorized access or data exposure is high or critical according to scope and impact.

## Independent agent roles

Use disjoint responsibilities and pass normalized artifacts rather than unstructured conversation:

1. planner defines the task contract and coverage map;
2. explorers search independently by review dimension;
3. localizers trace the smallest failing path and relevant location;
4. validators test the candidate against code, contracts, and executable checks;
5. classifiers set severity, confidence, finding type, and duplication;
6. regression checkers inspect behavior after fixes;
7. merge-decision combines only validated findings into the review packet.

The agent that discovers a candidate must not be the only agent that approves it. Parallel agents should use isolated worktrees and separate run state.

Record independence with one run record per role, including role, run ID, input artifact, output artifact, allowed input roles, and whether the role made an independent decision. Explorers must not read peer explorer output; validators may read the candidate they are assigned but must make an explicit independent decision. If the host cannot prove this boundary, record the review as having reduced independence.

## Finding policy

An actionable finding must state:

- what is wrong;
- the trigger or affected path;
- the user, data, security, or operational impact;
- evidence and exact location;
- the smallest correction direction;
- finding type;
- severity and confidence.

Prefer one finding per root cause. Combine duplicated observations while preserving all affected paths in the evidence.

The review packet must contain review ID, protocol version, mode, lifecycle status, base/head SHAs, assessment, findings, coverage surfaces, unverified surfaces, tool failures, agent runs, and limitations. Its machine-readable contract is references/schemas/review-packet.schema.json.

Use the following finding types:

- initial: found during the first generation;
- remaining: a prior problem still exists;
- fixed: a prior problem no longer exists;
- missed-initial: valid problem not found in the prior generation;
- fix-induced: introduced by the fix;
- new-scope: introduced by later scope;
- regression: existing behavior is broken;
- false-positive: the alleged failure is not supported;
- accepted-tradeoff: real concern intentionally accepted with evidence and ownership.

New findings are not suppressed to reduce review rounds. Trust is protected by evidence, confidence, grouping, impact-based priority, and an explicit coverage report.

## Safe verification

Fixture and repository code are untrusted input. Prefer static inspection. Execute a test or validation command only when the host explicitly records all of the following:

- an isolated workspace;
- a timeout;
- no credentials in the process environment;
- no unnecessary network access;
- a policy of static-only, isolated-read-only, or sandboxed.

Record the command, policy, network setting, timeout, and result in the verification section of the review packet. If any condition cannot be established, do not execute the command; record it as not-run or blocked and mark the surface unverified.

## Post-fix rule

For every new head SHA:

1. load prior state only to check whether prior findings were fixed;
2. run an independent full-PR review of the current state without relying on prior conclusions;
3. compare the new validated findings with prior findings;
4. classify the differences using the finding types above;
5. publish one current-head packet containing remaining and new actionable findings;
6. stop only when the current whole PR is clean under the recorded coverage and required checks.

## State invariants

- Every finding and review state records the head SHA it describes.
- A review result for an old head cannot complete a new head.
- A candidate without required evidence cannot be posted.
- A failed or unavailable check is recorded as a limitation, not silently treated as passing.
- The protocol does not promise zero missed defects; it makes coverage, uncertainty, and late discoveries observable.
