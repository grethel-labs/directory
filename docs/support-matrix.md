# Profile support matrix

| Profile | Upstream evidence | Project qualification |
| --- | --- | --- |
| FreeIPA Podman container on Rocky Linux 9.9 aarch64 (11 December, previous image pin) | Official FreeIPA AlmaLinux 9 image and Podman Quadlet. | Clean initialization, client network restrictions, persistent CA after container replacement, DNS, certificate issuance, revocation and automatic renewal passed. Encrypted off-host recovery into a new volume on the same host passed with the original CA. |
| FreeIPA Podman container on Debian 13 x86_64 (the Proxmox VE and usual OpsTend base) | Unchanged copy of the official FreeIPA AlmaLinux 9 image, Podman Quadlet. | 2026-12-22, Podman 5.4.2, AppArmor: installation, restart with the same CA, container lifecycle script, client network restriction and restore onto a replacement host passed. |
| FreeIPA Podman container on Fedora 43 x86_64 | Same image. | 2026-12-22, Podman 5.6.2, SELinux enforcing: the same checks passed; the restore was verified with the replacement script. |
| FreeIPA Podman container on openSUSE Tumbleweed x86_64 | Same image. | 2026-12-22, Podman 6.2.1, SELinux enforcing: installation, restart, lifecycle script and network restriction passed. Restore not run. openSUSE Leap not tried. |
| FreeIPA Podman container on aarch64 with the image pinned since 22 December | Same copy, arm64 digest. | Not checked. |
| FreeIPA Podman container on Alpine 3.22 | — | 2026-12-22: does not work. The profile is a Quadlet unit that systemd runs, and Alpine uses OpenRC and has no systemd. |
| Rocky Linux 9.9 x86_64 server on Proxmox | Official Rocky image and repositories. Red Hat documents equivalent IdM server requirements on RHEL 9. | Pending Proxmox apply and end-to-end acceptance. |
| Rocky Linux 9.9 aarch64 disposable server | Official Rocky image and repositories. | Signed package installation, uninterrupted clean apply, live integrated service checks, zero-change reconciliation and unattended encrypted restore with pinned-CA health passed. |
| Rocky Linux 9.9 client | Native ipa-client RPM. | Pending enrollment, access and reboot tests. |
| Ubuntu 24.04 LTS client | Ubuntu Universe freeipa-client. | Disposable ARM enrollment against the recovered server, repeat enrollment, reboot, Kerberos, NSS, PAM login and user-owned home creation passed. |
| Fedora 44 client | Fedora freeipa-client RPM. | Disposable ARM enrollment, repeat enrollment, reboot, Kerberos, NSS, PAM login, home creation and offline-to-online revocation passed. |
| Arch Linux client | The official package index returned no `freeipa-client`; the AUR lists community package `4.13.5-1`. Arch is outside the listed upstream role distributions. | Unsupported for automated enrollment. |
| Ubuntu, Fedora or Arch server and multiserver IPA | Outside the dedicated server profile. | Unsupported. |

[Ubuntu package catalog](https://packages.ubuntu.com/noble/freeipa-client) · [Fedora package catalog](https://packages.fedoraproject.org/pkgs/freeipa/freeipa-client/) · [Arch package index](https://archlinux.org/packages/) · [AUR package](https://aur.archlinux.org/packages/freeipa-client) · [Upstream client role](https://github.com/freeipa/ansible-freeipa/blob/v1.17.0/roles/ipaclient/README.md).

**Known limit: bootstrap passwords are 24–48 characters.** 48 installs; 64 stops the certificate authority setup, which cannot import the RA certificate's PKCS#12 file (`Pkcs12ImportUnknownError`, also reported in [#5](https://github.com/grethel-labs/directory/issues/5)). 49–63 are untested and refused. Why the importer fails is not established. Anything that generates these passwords must stay within 48.

The managed DNS profile supports reserved private namespaces under `.test`, `.internal` or `.home.arpa`. The IPA server subnet uses an octet-boundary IPv4 reverse zone. Explicit routed client scopes accept private `/8`, `/16`, and `/24` through `/30` networks. Classless client scopes use exact per-host reverse zones. IPv6, RFC 2317 CNAME redirection, and subdomains of externally registered domains are outside this profile. See the [workstation handoff](../integration/workstation/README.md) for delegation and the live gate.

See the IANA [root zone database](https://www.iana.org/domains/root/db) and [special-use domain list](https://www.iana.org/assignments/special-use-domain-names).

See the [acceptance record](acceptance.md) for the individual executed checks.
