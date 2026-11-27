<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/branding/logo-dark.svg">
  <img src="assets/branding/logo-light.svg" alt="Proposed directory logo" width="180">
</picture>

# directory

Deploys a dedicated FreeIPA server for Linux identities, Kerberos, internal DNS and a private CA. The toolkit includes private Proxmox provisioning, Linux enrollment, account policy and off-host disaster recovery.

**Status:** local RC2 candidate. Runtime acceptance is recorded per profile in the [support matrix](docs/support-matrix.md).

[Deployment](deploy/README.md) · [Operations](docs/operations/README.md) · [Service contract](docs/contract.md) · [Security](SECURITY.md)

## Quickstart

Use Python 3.12 or newer.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
bin/service validate --config examples/config.yaml --format json
bin/service plan --config examples/config.yaml --format json
python3 -m unittest discover -s tests
```

The versioned YAML example contains private lab addresses and protected references. Validation and planning run locally. [Install the pinned collection and provision a guest](deploy/README.md) before applying.

## Architecture and integration

FreeIPA owns Linux identity and private DNS and PKI. Authentik owns web identity and VPN OIDC and reads IPA through the [verified LDAPS handoff](integration/identity/README.md). Directory and recovery access use an independent private management path and do not require authentik or either VPN.

[Architecture](docs/architecture.md) · [Threat model](docs/threat-model.md) · [Implementation plan](docs/implementation-plan.md) · [OpsTend integration](integration/opstend/README.md) · [Artifact provenance](NOTICE.md)

## Development and license

Follow [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md). Project code is [Apache-2.0](LICENSE). Upstream packages and the [brand kit](docs/branding.md) retain their own terms.

> This project was created with substantial AI assistance. Review the implementation and qualification evidence before relying on it.
