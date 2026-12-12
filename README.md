<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/logo-dark.svg">
    <img src="assets/branding/logo-light.svg" alt="Directory by Grethel Labs" width="330">
  </picture>
</p>

# Directory

Directory is the Grethel Labs service for Linux users and groups, host enrollment, private DNS and private certificates. It packages upstream FreeIPA and keeps the directory, Kerberos realm, DNS and CA on a private management network.

| Feature | How it works |
| --- | --- |
| People and access | FreeIPA accounts and groups with host-based access controls and scoped sudo. A restricted LDAPS account can supply users and groups to authentik. |
| Hosts and DNS | FreeIPA enrollment with a pinned CA and a host-specific keytab. FreeIPA serves private forward and reverse DNS. |
| Certificates | FreeIPA's CA issues service certificates. Enrolled hosts can use certmonger for renewal. Operators can review and revoke certificates through FreeIPA. |
| Recovery | Dedicated management access, encrypted off-host backups and an isolated restore to the original realm and CA. |

**Status.** The [Podman profile](deploy/container.md) passed installation, administration, certificate renewal and encrypted volume recovery on Rocky Linux 9.9 aarch64. The [support matrix](docs/support-matrix.md) and [acceptance record](docs/acceptance.md) cover the remaining container and VM profiles.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/fleet-dark.svg">
  <img src="docs/diagrams/fleet-light.svg" alt="OpsTend connects over pinned HTTPS to FreeIPA on a dedicated Linux host. Enrolled clients use private DNS, Kerberos, LDAP and certificates.">
</picture>

## Deploy

- [Podman container](deploy/container.md) on a dedicated Linux host, with a private static address and persistent data.
- [Rocky Linux VM](deploy/README.md) with declarative policy, client enrollment and encrypted recovery.
- [OpsTend integration](integration/opstend/README.md) and [certificate operations](docs/operations/README.md#ca-and-service-certificates).
- [Directory panel](integration/opstend/README.md#directory-panel): a small container application that OpsTend runs next to the Directory. It shows people, groups, DNS records and enrolled hosts in the OpsTend web app, and it adds, locks and unlocks people and changes group members.

For offline validation of the VM manifest or the container configuration, set up Python 3.12 or newer:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
bin/service plan --config examples/config.yaml --format json
bin/container render --config examples/container.toml
python -m unittest discover -s tests
```

[Service contract](docs/contract.md) · [Architecture](docs/architecture.md) · [Security](SECURITY.md) · [License](LICENSE)
