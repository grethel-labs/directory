# OpsTend integration

The local Platform RC2 proposal defines typed directory handoff fields for the Kerberos realm, private DNS, verified LDAPS and protected CA and enrollment references. Directory owns service observations. Platform owns the proposed contract, dependencies and approval binding. OpsTend owns its executor and compatibility guardrails.

The service CLI preserves the proposed exit codes for success, invalid input, not implemented and unsupported. Runtime failures use the directory-local code documented in the [service contract](../../docs/contract.md). Registering directory mutations with either orchestrator requires coordination on targets, revisions, receipts and checkpoint reconciliation.

Directory precedes identity and workstation enrollment. Private routing, time, upstream DNS and independent recovery are its bootstrap dependencies. Neither authentik nor NetBird login is a bootstrap dependency.

The current Platform directory schema requires at least two distinct resolver addresses and the literal enrollment mechanism `ipa-one-time-enrollment`. This toolkit currently implements a single private IPv4 IPA resolver and an independently distributed host-scoped keytab. The keytab path needs its own negotiated mechanism and lifecycle evidence before emitting a ready Platform handoff. A second resolver must represent a real reachable listener and must pass the DNS gate. Keep the handoff gate unready until those requirements are reconciled and the observed LDAPS and enrollment checks pass.

Source in the sibling Platform checkout: `contracts/README.md` and the directory output definition in `schemas/environment.schema.json`.

The pinned FreeIPA client passes an OTP to a child process argument, including through interactive password prompting. The protected keytab flow keeps enrollment material out of process arguments. [FreeIPA client installer source](https://github.com/freeipa/freeipa/blob/release-4-13-4/ipaclient/install/client.py).
