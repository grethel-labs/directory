# Profile support matrix

| Profile | Upstream evidence | Project qualification |
| --- | --- | --- |
| Rocky Linux 9.9 x86_64 server on Proxmox | Official Rocky image and repositories. Red Hat documents equivalent IdM server requirements on RHEL 9. | Pending Proxmox apply and end-to-end acceptance. |
| Rocky Linux 9.9 aarch64 disposable server | Official Rocky image and repositories. | Pending local VM acceptance. |
| Rocky Linux 9.9 client | Native ipa-client RPM. | Pending enrollment, access and reboot tests. |
| Ubuntu 24.04 LTS client | Ubuntu Universe freeipa-client. | Pending enrollment, PAM/NSS, homes and reboot tests. |
| Fedora 44 client | Fedora freeipa-client RPM. | Pending enrollment, authselect and reboot tests. |
| Arch Linux client | ArchWiki documents a manual configuration. | Unsupported for automated enrollment. |
| Ubuntu, Fedora or Arch server and multiserver IPA | Outside the dedicated server profile. | Unsupported. |

[Ubuntu package catalog](https://packages.ubuntu.com/noble/freeipa-client) · [Fedora package catalog](https://packages.fedoraproject.org/pkgs/freeipa/freeipa-client/) · [ArchWiki manual client](https://wiki.archlinux.org/title/FreeIPA).
