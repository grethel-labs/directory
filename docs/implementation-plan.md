# RC2 implementation plan

1. Record the local contract and upstream pins. Validate versioned YAML, topology and secret references. Preserve scaffold exit semantics.
2. Provision the verified Rocky image via private Proxmox Cloud-init or a fenced local test VM. Render the same server, client and policy settings for Ansible.
3. Bring up DNS, CA and Kerberos, then install least-privilege HBAC, sudo, account, DNS and LDAPS policy. Exercise lifecycle and negative authorization with synthetic identities.
4. Enroll each native client and exercise PAM, NSS, homes, keytabs, bounded offline caching, reboot, revocation and unenrollment. Record results per profile.
5. Capture a full encrypted backup off-host. Restore into an isolated same-profile rebuild and exercise LDAP/TLS, Kerberos, DNS and CA. Keep destructive lifecycle separate from routine refresh.
6. Run repository checks, record package inventory and provenance, and publish acceptance evidence in the repository. Require observations from each claimed runtime profile before marking acceptance complete.
