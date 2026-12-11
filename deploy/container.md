# Run Directory in Podman

The profile uses FreeIPA's upstream AlmaLinux 9 image, pinned per architecture. It runs one systemd container in an isolated user namespace, with SELinux labels, a read-only root filesystem and a persistent `directory-ipa-data` volume. Use a dedicated Linux host or VM with Podman 5.8, nftables and cgroups v2. The host can run other tasks that do not depend on Directory, including independent recovery access.

## Prepare the private host

1. Reserve a dedicated, routable RFC 1918 subnet, static container address, private FQDN and DNS namespace. The first usable address is the Podman bridge gateway. The manifest supports a private `.internal`, `.home.arpa` or `.test` subdomain, and an IPv4 reverse zone on an octet boundary. Set reachable private upstream resolvers and independently synchronize the host clock.
2. The Quadlet puts the service address directly on a dedicated Podman bridge. Route access to the service IP through its Linux host and use the network boundary to allow only the approved client networks on TCP 53, 80, 88, 389, 443, 464 and 636 and UDP 53, 88 and 464. Permit container-initiated DNS only to the approved forwarders. The Quadlet does not publish ports on the host. Enter the allowed source prefixes under `client_networks`. Its nftables table permits the required IPA ports from those networks and permits container-initiated traffic only for DNS to the configured resolvers. IPv6 and public exposure are outside this profile. Use routed private networks or a VPN and delegate the IPA zones to the private address from your existing resolver.
3. Reserve a non-overlapping 65,536-ID `containers` range in both `/etc/subuid` and `/etc/subgid`. The dedicated profile uses the same range on recovery. Set aside at least 4 GiB of RAM and space for the filesystem, backups and directory data.
4. Copy [container.toml](../examples/container.toml) into your local deployment configuration and set the approved site values. Use Python 3.12 or newer on the controller. Mount or supply two different random passwords from protected files (24–128 ASCII letters, digits, or `_+-`, mode 0400 or 0600). Keep the Directory Manager password in independent recovery storage.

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

Stop the service in an approved maintenance window before taking a consistent copy of the complete named volume. Use an encrypted off-host repository with protected credentials. Preserve data ownership, the SELinux context, the exact image digest, and the original hostname, IP, volume name and user namespace range. Keep a separate copy of the public CA and its fingerprint. Run a restore in a fenced host, verify the original CA, DNS, a Kerberos login and a service certificate before admitting clients. Keep the original server fenced when starting a replacement for the same realm. Follow the [upstream container backup and restore procedure](https://github.com/freeipa/freeipa-container#backup-and-restore).

The VM toolkit's Ansible deployment and recovery jobs target Rocky guests. The Podman profile uses the native FreeIPA interface and volume lifecycle.
