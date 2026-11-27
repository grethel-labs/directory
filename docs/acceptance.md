# RC2 acceptance record

The 27 November 2026 qualification uses disposable systems and synthetic credentials.

| Check | Evidence |
| --- | --- |
| CLI schema, redaction and exit codes | The controller suite passed seven cases on Python 3.12 and 3.14, including exact restore-target confirmation. |
| Playbook syntax | The lifecycle playbooks and disposable server authorization play passed Ansible syntax checks against collection 1.17.0. |
| OpenTofu | OpenTofu 1.13.10 verified the BPG 0.124.0 provider signature and validated the module against its locked schema. The mocked private VM and public-address rejection plans passed. Proxmox API apply remains untested. |
| Publisher checksum signatures | GnuPG verified the OpenTofu 1.13.10 release manifest and the manifests for both Rocky 9.9 image architectures, both Fedora 44 image architectures, Ubuntu Noble 20261017 and Restic 0.20.0. The signer fingerprints matched the official keys. |
| Rocky Linux VM | Verified the official 9.9 aarch64 image SHA-256 and booted it under QEMU/HVF. The guest reported SELinux enforcing. The installed IPA server, DNS and health-check RPMs reported RSA/SHA-256 signatures under Rocky key ID `702D426D350D275D`. |
| Initial FreeIPA installation | A disposable apply reached Directory Server, KDC, Dogtag and OTP daemon setup. Certmonger reported monitored IPA and Dogtag requests. Host storage exhaustion interrupted the first apply. The retry lost SSH during HTTP setup. The restarted fixture had an incomplete configuration and its upstream uninstall ended after a Dogtag and D-Bus timeout. A fresh checksum-backed guest booted and passed platform and package preflight. The hypervisor then reported `io-error` and `nospace` during package installation. The guest resumed after reclaiming generated test files, completed the signed RPM installation and completed Directory Server and KDC setup. Dogtag reported the CA subsystem running and certmonger showed seven monitored requests. Full apply, repeat apply, DNS, client and authorization acceptance are pending. |
| Client image checks | Verified and downloaded the Fedora 44 and Ubuntu 24.04 aarch64 image bytes. A disposable Fedora Cloud guest booted and installed `freeipa-client 4.13.4-3.fc44` with RSA/SHA-256 under Fedora key ID `DBFCF71C6D9F90A6`. A disposable Ubuntu 24.04 guest booted and installed `freeipa-client 4.11.1-2` from the signed archive. The installed Ubuntu client exposes the CA file, keytab, home-directory and offline-password options used by the toolkit. Enrollment remains pending on both profiles. |
| Off-host transport | The verified Restic 0.20.0 ARM binary initialized an encrypted repository from the guest through host-key-pinned SFTP on a separate loopback-only fixture. A synthetic-file round trip with Restic 0.20.0 checked the exact snapshot ID and byte-for-byte recovery with `--verify`. The rebuilt guest also uploaded and restored a synthetic file over the pinned, encrypted off-host SFTP path. Full IPA capture and verified restore remain pending. |
| Independent guest access | Pinned management SSH and local sudo remained usable in the disposable Rocky guest while IPA Directory Server was stopped. Console recovery remains pending. |
| SBOM | The CycloneDX 1.6 schema validated the package inventory. |

The [support matrix](support-matrix.md) distinguishes publisher evidence from runtime qualification. The [disposable acceptance procedures](../integration/acceptance/README.md) describe the remaining gates.
