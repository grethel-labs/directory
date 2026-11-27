# Deploy the directory

Use a dedicated Rocky Linux 9.9 guest with SELinux enforcing, a fixed RFC 1918 address and independent console access. The branch targets Proxmox VE 9.3 with an x86_64 guest. The acceptance matrix tracks actual qualification.

## Prepare the controller

Python 3.12 or newer, OpenSSH, a dedicated SSH identity and a known-hosts file pinned through the guest console are required. Load the independent management identity into an SSH agent and point `ssh_identity_public_key` at its public key.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
mkdir -p local
bin/fetch-artifact freeipa-collection local/freeipa-1.17.0.tar.gz
ansible-galaxy collection install --no-deps -p .ansible/collections local/freeipa-1.17.0.tar.gz
bin/service validate --config examples/config.yaml --format json
bin/service plan --config examples/config.yaml --format json
```

## Provision a Proxmox guest

1. Download the official Rocky image with `bin/fetch-artifact rocky-amd64 local/rocky.qcow2`. Import it into a dedicated cloud-init template using the [Proxmox Cloud-Init guide](https://pve.proxmox.com/wiki/Cloud-Init_Support). Record the downloaded digest with the template ID. Use a single boot disk on the configured interface and match the template disk settings. Set the target size at or above the template disk size.
2. Use the vetted private bridge and keep datacenter and node firewall infrastructure enabled. Allocate a private static address. Map the template, bridge, IP and gateway in `infrastructure/proxmox/site.auto.tfvars`. Supply the public SSH key path, bootstrap DNS, Proxmox HTTPS origin, per-source firewall IPs, storage and VM resources. See [the example inputs](../infrastructure/proxmox/site.tfvars.example).
3. Supply a scoped API token through the provider's runtime `PROXMOX_VE_API_TOKEN` environment reference. Trust the Proxmox HTTPS certificate through the controller trust store. Use `OPENTOFU_ENFORCE_GPG_VALIDATION=true tofu -chdir=infrastructure/proxmox init -lockfile=readonly`, then review a local plan and apply against the authorized disposable target. Cloud-init receives the public key and nonsecret network settings.
4. Pin the guest SSH host key from the Proxmox console. Ensure the private DNS forward and reverse namespace is available for IPA ownership and that time sources and forwarders are reachable. The server preflight owns its dedicated Chrony configuration and waits for synchronization before invoking IPA.
5. Copy the example YAML to an ignored local file. Resolve its secret files through your runtime secret store with mode 0400 or 0600, owned by root or the management principal in a protected directory. Enable the independent console and SSH account before applying.

```sh
bin/service apply --config local/site.yaml --format json
bin/service status --config local/site.yaml --format json
bin/service health --config local/site.yaml --format json
```

For enrollment, account administration, CA lifecycle and off-host recovery, see the [operator runbook](../docs/operations/README.md).
