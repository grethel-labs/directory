# Upstream provenance and notices

The directory project uses Apache-2.0. The toolkit downloads or invokes the following upstream components. Refer to their respective licenses and notices.

| Component | Pin and verification | Provenance |
| --- | --- | --- |
| Rocky Linux GenericCloud | 9.9 image build 20261112.0. SHA-256 values from the official per-image CHECKSUM. | [Image release and checksum signatures](https://download.rockylinux.org/pub/rocky/9.9/images/x86_64/), [Rocky legal](https://rockylinux.org/legal). Rocky packages use their respective licenses. |
| FreeIPA and integrated service RPMs | IPA server and DNS 4.13.4-1.el9_9.1, Healthcheck 0.19-1.el9. Native RPM signature verification with Rocky's trust roots. | [FreeIPA release](https://www.freeipa.org/release-notes/4-13-4.html), [Rocky AppStream packages](https://download.rockylinux.org/pub/rocky/9.9/AppStream/x86_64/os/Packages/i/). FreeIPA is GPL-3.0-or-later. |
| ansible-freeipa | Galaxy 1.17.0 package verified against the publisher API SHA-256. Upstream v1.17.0 source commit `e37f190ee17ae474e97d17291f9fd583aca6df78` reports a verified GitHub signature. | [Upstream tag and GPL license](https://github.com/freeipa/ansible-freeipa/tree/v1.17.0), [Galaxy artifact metadata](https://galaxy.ansible.com/api/v3/plugin/ansible/content/published/collections/index/freeipa/ansible_freeipa/versions/1.17.0/). |
| OpenTofu | 1.13.10. Verified the published SHA256SUMS signature with release key `E3E6E43D84CB852EADB0051D0C0AF313E5FD9F80` and checked the downloaded controller archive against it. | [Release and signature assets](https://github.com/opentofu/opentofu/releases/tag/v1.13.10), [MPL-2.0 license](https://github.com/opentofu/opentofu/blob/v1.13.10/LICENSE). |
| BPG Proxmox provider | 0.124.0. Registry-signed lock checksums validated by OpenTofu, key ID `0B3405B36193A495`. | [Provider release and license](https://github.com/bpg/terraform-provider-proxmox/tree/v0.124.0). |
| Proxmox VE | 9.3 installer SHA-256 from Proxmox. | [Official downloads](https://proxmox.com/en/downloads/proxmox-virtual-environment), [Proxmox source](https://git.proxmox.com/). |
| Native clients | Fedora 44 `4.13.4-3.fc44`, Ubuntu 24.04 LTS `4.11.1-2` and Rocky 9.9 `4.13.4-1.el9_9.1`. Native repositories enforce RPM signatures or signed APT metadata. | [Fedora source and licensing](https://packages.fedoraproject.org/pkgs/freeipa/freeipa-client/), [Ubuntu package and copyright](https://packages.ubuntu.com/noble/freeipa-client). |
| Client cloud images | Fedora Cloud 44-1.7 and Ubuntu Noble 20261017. Image SHA-256 values from publisher manifests. | [Fedora release images](https://download.fedoraproject.org/pub/fedora/linux/releases/44/Cloud/), [Ubuntu daily image and signatures](https://cloud-images.ubuntu.com/noble/20261017/). |
| Restic | 0.20.0, pinned against SHA256SUMS. | [Release and signature assets](https://github.com/restic/restic/releases/tag/v0.20.0), [BSD-2-Clause license](https://github.com/restic/restic/blob/v0.20.0/LICENSE). |
| Controller Python packages | Exact versions and distribution hashes in `requirements.txt`. | [PyPI](https://pypi.org/), package metadata in the [controller SBOM](sbom.cdx.json). |

The [artifact manifest](config/artifacts.json) contains the expected digests. The fetch tool enforces the pinned digests. A signed checksum listed upstream and its local signature verification are distinct evidence. This branch verified provider signatures through OpenTofu and verified the Rocky, Fedora, Ubuntu and Restic checksum signatures against their publisher fingerprints. RPM and APT repositories resolve optional and transitive dependencies from signed catalogs. The backup includes an installed guest package inventory with RPM licenses for rebuild and audit.

The regenerated architecture SVG embeds Excalifont through the existing Grethel Labs excaliplant renderer. See its [font notices](https://github.com/grethel-labs/excaliplant/blob/main/THIRD_PARTY_NOTICES.md).
