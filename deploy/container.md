# Run Directory in Podman

The profile uses FreeIPA's upstream AlmaLinux 9 image, pinned per architecture by digest. It is pulled from an unchanged copy at `ghcr.io/grethel-labs/directory-freeipa`, because quay.io removes superseded digests ([source and digest](../config/freeipa-image.json)). It runs one systemd container in an isolated user namespace, with SELinux labels, a read-only root filesystem and a persistent `directory-ipa-data` volume. Use a dedicated Linux host or VM with Podman 5.4 or newer, nftables and cgroups v2. The host can run other tasks that do not depend on Directory, including independent recovery access.

## Prepare the private host

1. Reserve a dedicated, routable RFC 1918 subnet, static container address, private FQDN and DNS namespace. The first usable address is the Podman bridge gateway. The manifest supports a private `.internal`, `.home.arpa` or `.test` subdomain, and an IPv4 reverse zone on an octet boundary. Set reachable private upstream resolvers, on other machines or on an address of the Directory host itself (not loopback; the firewall then admits DNS to it and nothing else), and independently synchronize the host clock.
2. The Quadlet puts the service address directly on a dedicated Podman bridge. Route access to the service IP through its Linux host and use the network boundary to allow only the approved client networks on TCP 53, 80, 88, 389, 443, 464 and 636 and UDP 53, 88 and 464. Permit container-initiated DNS only to the approved forwarders. The Quadlet does not publish ports on the host. Enter the allowed source prefixes under `client_networks`. Its nftables table permits the required IPA ports from those networks and permits container-initiated traffic only for DNS to the configured resolvers. IPv6 and public exposure are outside this profile. Use routed private networks or a VPN and delegate the IPA zones to the private address from your existing resolver.
3. Reserve a non-overlapping 65,536-ID `containers` range in both `/etc/subuid` and `/etc/subgid`. The dedicated profile uses the same range on recovery. Set aside at least 4 GiB of RAM and space for the filesystem, backups and directory data.
4. Copy [container.toml](../examples/container.toml) into your local deployment configuration and set the approved site values. Use Python 3.12 or newer on the controller. Mount or supply two different random passwords from protected files (24–48 ASCII letters, digits, or `_+-`, mode 0400 or 0600; with 64 characters the certificate authority setup fails). Keep the Directory Manager password in independent recovery storage.

## First start

Run from a trusted checkout on the dedicated host. Start with an empty volume only for a new realm.

```sh
sudo python3.12 bin/container bootstrap-secret --config local/container.toml \
  --admin-file /run/credentials/directory/admin \
  --manager-file /run/credentials/directory/manager
python3.12 bin/container render --config local/container.toml --bootstrap > local/directory-ipa.container
python3.12 bin/container render --config local/container.toml --network > local/directory-ipa.network
python3.12 bin/container render --config local/container.toml --firewall > local/directory-ipa.nft
sudo nft -c -f local/directory-ipa.nft
sudo install -d /etc/containers/systemd
sudo install -m 0644 local/directory-ipa.network local/directory-ipa.container local/directory-ipa.nft /etc/containers/systemd/
sudo systemctl daemon-reload
sudo systemctl start directory-ipa.service
```

Using the same IP in FreeIPA's DNS records and on its container interface lets internal services such as Dogtag reach each other directly. The first Quadlet uses the approved bootstrap resolvers until IPA's DNS is running. Podman passes install options through a protected secret mount. The upstream installer consumes them inside the container. Allow several minutes for Dogtag to initialize. Check `sudo podman healthcheck run directory-ipa`, DNS on the private IP and a verified HTTPS or Kerberos request. Use the private suffix as the DNS search domain where required.

After confirming the new realm, render the steady-state unit. It uses FreeIPA's own DNS within the container and loads the populated volume with the same hostname and IP.

```sh
python3.12 bin/container render --config local/container.toml > local/directory-ipa.container
sudo install -m 0644 local/directory-ipa.container /etc/containers/systemd/directory-ipa.container
sudo systemctl daemon-reload
sudo systemctl restart directory-ipa.service
sudo podman secret rm directory-ipa-bootstrap
```

Copy `/etc/ipa/ca.crt` from the container using the trusted host console or pinned management SSH, then verify its fingerprint there. Use [the OpsTend handoff](../integration/opstend/README.md) to connect the fleet. Use the FreeIPA UI or its native CLI to manage people, hosts, DNS zones, records and [certificates](../docs/operations/README.md#ca-and-service-certificates).

## Backup and recovery

`tests/integration/container-replacement.sh` checks a restore on a disposable realm: run
`prepare` on the source before the backup and `verify` on the replacement afterwards. After
restoring a real realm, apply again every account, host and certificate revocation made
after the snapshot before clients reconnect: the restored data does not know them.

Install Restic 0.20.0 from the [pinned artifact manifest](../config/artifacts.json) at
`/usr/local/bin/restic`. Use a separate SFTP server and the [pinned SSH transport](../docs/operations/README.md#independent-backup-and-restore).
The root-owned mode-0600 repository file contains a single `sftp:ALIAS:/repository/path`
line. Keep its Restic password as a protected credential and initialize the encrypted
repository independently.

In a maintenance window, stop Directory and capture the entire volume. Restart the
source after the backup operation. Store the reported full snapshot ID and CA
fingerprint with the deployment manifest in independent recovery storage.

```sh
sudo systemctl stop directory-ipa.service
sudo python3.12 bin/container-recovery backup --config local/container.toml \
  --repository-file /etc/directory/container-repository \
  --password-file /run/credentials/directory/container-backup-password
sudo systemctl start directory-ipa.service
```

For recovery, prepare a fenced Linux host with the same architecture, image pin,
container address, FQDN and subordinate UID and GID allocations. Fence the original
provider. The replacement needs an empty Podman storage slot for `directory-ipa-data`.
Repeat the original FQDN to acknowledge the fenced restore target.

```sh
sudo python3.12 bin/container-recovery restore --config local/container.toml \
  --repository-file /etc/directory/container-repository \
  --password-file /run/credentials/directory/container-backup-password \
  --snapshot FULL_SNAPSHOT_ID --ca-sha256 TRUSTED_CA_SHA256 \
  --confirm-fenced-host ipa01.ipa.lab.test
```

A snapshot is bound to the image digest it was taken with. Restore it with the Directory version that took it.

Restore verifies the encrypted snapshot contents, the IPA identity, CA fingerprint and
ownership before it places the recovered volume. The existing volume is protected from
replacement. Use the steady-state Quadlet to start the recovered realm. Verify the
original CA, authoritative DNS, Kerberos authentication and certificate issuance
before allowing clients to reconnect.

The [native Rocky VM toolkit](README.md) has its own recovery procedure.
