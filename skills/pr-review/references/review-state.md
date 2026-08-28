# Review state

Persist one state document per review generation. The canonical shape is references/schemas/review-state.schema.json.

Minimum state:

- review ID;
- base and head SHAs;
- protocol version;
- mode and lifecycle status;
- start and completion timestamps;
- covered surfaces and unverified surfaces;
- tool failures;
- Finding IDs;
- model profile and run metadata when applicable;
- event history.

The state is an audit record, not a prompt shortcut. A post-fix reviewer may use prior state to check whether a finding was fixed, but must independently review the complete current PR before declaring the new generation clean.
