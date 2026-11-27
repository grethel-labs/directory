# 0002. Dedicated FreeIPA server and native clients

Use a dedicated Rocky Linux 9.9 GenericCloud guest, signed Rocky RPMs, and the upstream freeipa.ansible_freeipa collection to install the integrated 389 Directory Server, Kerberos, Dogtag CA and DNS services. Proxmox uses a full clone of a checksum-verified template on a private bridge. Use the same OS build on aarch64 for local VM qualification. Red Hat support statements apply to RHEL. Rocky qualification is the responsibility of this project.

Use native client packages with upstream enrollment, SSSD, PAM and NSS. Qualify Rocky 9.9, Ubuntu 24.04 LTS and Fedora 44 separately. Arch is outside the automated profile pending an official package and an enrollment and recovery test. Record package selection and actual results independently of the OS decision.

Sources: [Rocky image release](https://download.rockylinux.org/pub/rocky/9.9/images/x86_64/), [IdM requirements](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html/installing_identity_management/preparing-the-system-for-ipa-server-installation_installing-identity-management), [Ansible collection releases](https://github.com/freeipa/ansible-freeipa/releases).
