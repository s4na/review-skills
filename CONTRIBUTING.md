# Contributing

## Change boundaries

Keep the review contract model- and host-agnostic. A model profile may change orchestration, context selection, tool use, or output stabilization, but it must not weaken the evidence requirements, severity definitions, or full-current-PR re-review rule.

Do not add a new model profile based only on a prompt preference. Add a reproducible evaluation manifest and report the model identifier, protocol version, skill revision, tools, and relevant run settings.

## Evaluation requirements

Reviewers used for blind evaluation must not receive gold labels, peer findings, previous review output, or the identity of the model being compared. Keep private or proprietary cases outside this repository.

Every new protocol behavior should have at least one public fixture or a documented reason why it can only be tested in a private holdout.

## Pull requests

Before opening a pull request, run:

```bash
python3 scripts/validate.py
python3 -m unittest discover -s tests -v
```

Describe changes, validation results, blind-evaluation impact, and any known limitations. Do not include secrets, customer code, or hidden holdout labels.
