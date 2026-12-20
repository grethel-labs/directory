# Changelog

Releases are published by `.github/workflows/release.yml` on every merge to `main` that
calls for one; the notes of each [GitHub release](https://github.com/grethel-labs/directory/releases) are the changelog from
then on, written from the Conventional Commit titles of the merged pull requests
([rules](https://github.com/grethel-labs/.github/blob/main/actions/README.md)). This file
keeps the history before that.

## Unreleased

- Directory panel 0.3.1 (adapter 0.3.1): the panel refuses membership changes in groups that carry rights in the Directory (`admins`, `trust admins`, `editors`, `opstend-applications`, groups inside them and groups with a FreeIPA role) and password resets of anyone who holds such rights; the preview shows these refusals too.
- Directory panel adapter 0.1.1: the panel with the fixed list of people; the adapter's version goes up with every change, so that OpsTend offers it as an update.
- Directory panel: the list of people shows each person's groups again; FreeIPA's search lists memberships only with `all`.
- Directory panel adapter: a check without a port, `directory-panel --version` in the running container, so that its draft can pass an OpsTend sandbox and be approved.
- Directory panel adapter: OpsTend builds the panel image from this repository at a fixed commit until a release names a signed image by digest.
- Directory panel: read back every lock, unlock and membership change; never lock OpsTend's own account `opstend`; accept existing group names with spaces for membership changes.
- Add the Directory panel (`panel/`, image `ghcr.io/grethel-labs/directory-panel`), which brings people, groups, DNS records and enrolled hosts into the OpsTend web app through FreeIPA's JSON-RPC API and OpsTend's panel standard.
- Add a dedicated Podman Quadlet profile for the official FreeIPA image, pinned per architecture.
- Describe the default OpsTend connection, private CA handoff and service certificate lifecycle.
- Back up stopped FreeIPA container volumes to encrypted off-host Restic storage and verify CA continuity on restore.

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
- Pin the qualified Certmonger RPM and exercise native automatic renewal with a disposable Dogtag profile.
- Reject unverified public IPA names and unusable guest or gateway addresses in direct OpenTofu plans.
- Accept explicitly delegated routed workstation subnets and manage exact host PTR zones for classless subnets. Add access VLAN support to the private Proxmox module.
- Manage the optional per-user LDAP mail attribute used by the installed Identity source and test the exact synchronization filters in the disposable authorization play.

## Initial scaffold

- Initial documentation and local validation scaffold; deployment was pending.
