# Directory CLI contract

Run `bin/service OPERATION --config PATH --format json` from a controller with the pinned Python environment. The input is [versioned YAML](../examples/config.yaml) validated against the [strict JSON Schema](../schemas/directory.schema.json) and network and identity invariants. The strict legacy JSON scaffold example retains its original outputs.

| Operation | Versioned configuration behavior |
| --- | --- |
| validate | Check schema, addressing, unique host identities and access memberships locally. Optional application group memberships must be subsets of web eligibility. |
| plan | Emit a redacted, deterministic apply summary without resolving secrets or contacting hosts. |
| apply | Reconcile the dedicated IPA guest, DNS, accounts, entitlement groups, HBAC, sudo and optional LDAPS policy. |
| status, health | Observe service state and, for health, exercise DNS, Kerberos, LDAPS and HTTPS. |
| enroll, unenroll | Select one declared client with `--target FQDN`. |
| backup | Produce a full IPA backup, verify its encrypted off-host snapshot and return its full `snapshot_id`. |
| restore | Restore a selected full snapshot into an empty guest in the drill environment. Requires `--confirm-restore FQDN`. |
| upgrade | Returns `not_implemented` while the package upgrade path is being qualified. |
| destroy | Returns `unsupported`. Retire clients with `unenroll`. VM deletion requires separate custody and the OpenTofu resource protects against deletion. |

JSON results contain the service, operation and result. Apply and other runtime operations expose a generic failure status and suppress raw runner output. Exit codes are `0` for success, `2` for invalid configuration, `3` for `not_implemented`, `4` for `unsupported`, and `5` for execution or dependency failure. The CLI uses a local workspace lock. Run from a single designated controller.

Platform owns the proposed shared contract and OpsTend owns its registered action interface. See the [integration notes](../integration/opstend/README.md) for the current boundary.
