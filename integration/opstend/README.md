# OpsTend integration

The local Platform RC2 proposal defines typed directory handoff fields for the Kerberos realm, private DNS, verified LDAPS and protected CA and enrollment references. Directory owns service observations. Platform owns the proposed contract, dependencies and approval binding. OpsTend owns its executor and compatibility guardrails.

The service CLI preserves the proposed exit codes for success, invalid input, not implemented and unsupported. Runtime failures use the directory-local code documented in the [service contract](../../docs/contract.md). Registering directory mutations with either orchestrator requires coordination on targets, revisions, receipts and checkpoint reconciliation.

Directory precedes identity and workstation enrollment. Private routing, time, upstream DNS and independent recovery are its bootstrap dependencies. Neither authentik nor NetBird login is a bootstrap dependency.
