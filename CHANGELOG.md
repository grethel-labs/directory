# Changelog

## Unreleased

- Added strict versioned YAML, deterministic CLI plans and Ansible operations for private FreeIPA.
- Pinned Rocky Linux, FreeIPA RPMs, ansible-freeipa, OpenTofu, the Proxmox provider and Restic.
- Added scoped Proxmox provisioning, IPA access and DNS policy, pinned client CA enrollment, Authentik LDAPS handoff and full encrypted recovery workflows.
- Recorded per-profile qualification and incomplete acceptance in the support matrix.

- Organized provisioning, Ansible roles, schemas, integration handoffs and acceptance tests in the RC2 layout.
- Added configurable Proxmox resources, exact managed host-group and DNS reconciliation, and a full backup snapshot receipt with restore identity checks.
- Added a disposable enrolled-client reboot probe for keytab, Kerberos, NSS and PAM account policy.
- Configure chrony before IPA installation so the upstream nested client can skip NTP and preserve its server time configuration.
- Normalize DNS update-policy whitespace before submitting exact host grants to FreeIPA.
- Escape host principals for BIND, validate the policy against the installed parser and reload the authoritative zone after a change.
- Extend Dogtag's startup window during a full restore and run the encrypted recovery check from a fenced CI fixture when supplied.
- Keep transient Kerberos probe files out of Ansible's configuration change counts.
- Scope inherited LDAP reads to the dedicated authentik bind's synchronization data and accept upstream no-change responses during reapply.
- Continue client retirement when native uninstall has already disabled the host principal, so the managed DNS records are still removed.
- Reconcile exact application entitlement groups and scope authentik LDAP visibility to the declared set.
- Disable LDAP password grace binds after expiry through native FreeIPA policy and add a disposable account lifecycle probe.

## Initial scaffold

- Initial documentation and local validation scaffold; deployment was pending.
