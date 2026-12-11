# Profile support matrix

| Profile | Upstream evidence | Project qualification |
| --- | --- | --- |
| FreeIPA Podman container on Rocky Linux 9.9 aarch64 | Official FreeIPA AlmaLinux 9 image and Podman Quadlet. | Clean initialization, client network restrictions, persistent CA after container replacement, DNS, certificate issuance, revocation and automatic renewal passed. Encrypted off-host recovery into a new volume on the same host passed with the original CA. |
| FreeIPA Podman container on x86_64 | Official FreeIPA image digest pinned for x86_64. | Pending container acceptance. |
| Rocky Linux 9.9 x86_64 server on Proxmox | Official Rocky image and repositories. Red Hat documents equivalent IdM server requirements on RHEL 9. | Pending Proxmox apply and end-to-end acceptance. |
| Rocky Linux 9.9 aarch64 disposable server | Official Rocky image and repositories. | Signed package installation, uninterrupted clean apply, live integrated service checks, zero-change reconciliation and unattended encrypted restore with pinned-CA health passed. |
| Rocky Linux 9.9 client | Native ipa-client RPM. | Pending enrollment, access and reboot tests. |
| Ubuntu 24.04 LTS client | Ubuntu Universe freeipa-client. | Disposable ARM enrollment against the recovered server, repeat enrollment, reboot, Kerberos, NSS, PAM login and user-owned home creation passed. |
| Fedora 44 client | Fedora freeipa-client RPM. | Disposable ARM enrollment, repeat enrollment, reboot, Kerberos, NSS, PAM login, home creation and offline-to-online revocation passed. |
| Arch Linux client | The official package index returned no `freeipa-client`; the AUR lists community package `4.13.5-1`. Arch is outside the listed upstream role distributions. | Unsupported for automated enrollment. |
| Ubuntu, Fedora or Arch server and multiserver IPA | Outside the dedicated server profile. | Unsupported. |

[Ubuntu package catalog](https://packages.ubuntu.com/noble/freeipa-client) · [Fedora package catalog](https://packages.fedoraproject.org/pkgs/freeipa/freeipa-client/) · [Arch package index](https://archlinux.org/packages/) · [AUR package](https://aur.archlinux.org/packages/freeipa-client) · [Upstream client role](https://github.com/freeipa/ansible-freeipa/blob/v1.17.0/roles/ipaclient/README.md).

The managed DNS profile supports reserved private namespaces under `.test`, `.internal` or `.home.arpa`. The IPA server subnet uses an octet-boundary IPv4 reverse zone. Explicit routed client scopes accept private `/8`, `/16`, and `/24` through `/30` networks. Classless client scopes use exact per-host reverse zones. IPv6, RFC 2317 CNAME redirection, and subdomains of externally registered domains are outside this profile. See the [workstation handoff](../integration/workstation/README.md) for delegation and the live gate.

See the IANA [root zone database](https://www.iana.org/domains/root/db) and [special-use domain list](https://www.iana.org/assignments/special-use-domain-names).

See the [acceptance record](acceptance.md) for the individual executed checks.
