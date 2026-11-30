# OpsTend integration

The local Platform RC2 proposal defines typed directory handoff fields for the Kerberos realm, private DNS, verified LDAPS and protected CA and enrollment references. Directory owns service observations. Platform owns the proposed contract, dependencies and approval binding. OpsTend owns its executor and compatibility guardrails.

The service CLI preserves the proposed exit codes for success, invalid input, not implemented and unsupported. Runtime failures use the directory-local code documented in the [service contract](../../docs/contract.md). Registering directory mutations with either orchestrator requires coordination on targets, revisions, receipts and checkpoint reconciliation.

Directory precedes identity and workstation enrollment. Private routing, time, upstream DNS and independent recovery are its bootstrap dependencies. Neither authentik nor NetBird login is a bootstrap dependency.

Platform revision `098ca9a` accepts one private IPv4 resolver and the `ipa-host-keytab` enrollment mechanism. An offline check validated a synthetic Directory handoff-v2 against the sibling schemas using the exact example app groups, an independent CA fingerprint field, and credential references. The validation rejected an empty resolver list and an undeclared enrollment mechanism. A second resolver needs its own reachable listener and observed DNS evidence.

The checked handoff carried `unknown` readiness checks and synthetic revision and target digests. Platform still needs authenticated observations bound to the reviewed deployment target and a combined authentik and FreeIPA acceptance run. See `contracts/README.md`, `schemas/handoff.schema.json` and the Directory output definition in `schemas/environment.schema.json` in the Platform checkout.

The Directory owner schema accepts the real routed workstation address when its reviewed private CIDR appears in `client_reverse_subnets`. An offline check used the tracked `/30` candidate and Ubuntu profile from Platform `b5d7084`. Its existing projection sends the routed address without this new field. A Platform owner projection can use the workstation network's IPv4 CIDR after updating its Directory pin. The installed routing, resolver delegation and authenticated enrollment observations still gate readiness. [Workstation handoff](../workstation/README.md).

The pinned FreeIPA client passes an OTP to a child process argument, including through interactive password prompting. The protected keytab flow keeps enrollment material out of process arguments. [FreeIPA client installer source](https://github.com/freeipa/freeipa/blob/release-4-13-4/ipaclient/install/client.py).
