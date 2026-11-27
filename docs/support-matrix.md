# Profile support matrix

| Profile | Upstream evidence | Project qualification |
| --- | --- | --- |
| Rocky Linux 9.9 x86_64 server on Proxmox | Official Rocky image and repositories. Red Hat documents equivalent IdM server requirements on RHEL 9. | Pending Proxmox apply and end-to-end acceptance. |
| Rocky Linux 9.9 aarch64 disposable server | Official Rocky image and repositories. | Signed package installation, live integrated service checks, zero-change reconciliation and an unattended encrypted restore with pinned-CA health passed. An uninterrupted clean apply remains open. |
| Rocky Linux 9.9 client | Native ipa-client RPM. | Pending enrollment, access and reboot tests. |
| Ubuntu 24.04 LTS client | Ubuntu Universe freeipa-client. | Disposable ARM enrollment against the recovered server, repeat enrollment, reboot, Kerberos, NSS, PAM login and user-owned home creation passed. |
| Fedora 44 client | Fedora freeipa-client RPM. | Disposable ARM enrollment, repeat enrollment, reboot, Kerberos, NSS, PAM login, home creation and offline-to-online revocation passed. |
| Arch Linux client | The official package index returned no `freeipa-client`; the AUR lists community package `4.13.5-1`. Arch is outside the listed upstream role distributions. | Unsupported for automated enrollment. |
| Ubuntu, Fedora or Arch server and multiserver IPA | Outside the dedicated server profile. | Unsupported. |

[Ubuntu package catalog](https://packages.ubuntu.com/noble/freeipa-client) · [Fedora package catalog](https://packages.fedoraproject.org/pkgs/freeipa/freeipa-client/) · [Arch package index](https://archlinux.org/packages/) · [AUR package](https://aur.archlinux.org/packages/freeipa-client) · [Upstream client role](https://github.com/freeipa/ansible-freeipa/blob/v1.17.0/roles/ipaclient/README.md).

The managed DNS profile supports IPv4 on octet-boundary networks and reserved private namespaces under `.test`, `.internal` or `.home.arpa`. A subdomain of an externally registered domain requires separately verified delegation and is outside this profile. IPv6 and RFC 2317 classless reverse delegation are outside this profile.

See the IANA [root zone database](https://www.iana.org/domains/root/db) and [special-use domain list](https://www.iana.org/assignments/special-use-domain-names).

See the [acceptance record](acceptance.md) for the individual executed checks.
