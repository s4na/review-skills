# GitHub delivery modes

## Analysis-only

Return the current-head assessment, validated findings, coverage, unverified surfaces, and test/CI caveats. Do not post comments.

## Inline review

Validate each finding against the current head, anchor it to the smallest relevant changed location, and post only evidence-backed actionable findings. Group related findings in the review summary when they share a root cause.

## After a new commit

Treat the commit as a new review generation:

1. record the new head SHA;
2. verify prior findings;
3. perform a fresh full-PR review;
4. classify fixed, remaining, missed-initial, fix-induced, new-scope, regression, false-positive, and accepted-tradeoff items;
5. post one current-head packet containing all actionable findings.

Never suppress a valid new finding merely because it was not present in the first review. The way to reduce trust-damaging churn is to improve first-pass coverage, evidence quality, grouping, and transparency—not to hide later defects.
