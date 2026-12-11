# RC2 implementation plan

1. Record the local contract and upstream pins. Validate versioned YAML, topology and secret references. Preserve scaffold exit semantics.
2. Provision the verified Rocky image via private Proxmox Cloud-init or a fenced local test VM. Render the same server, client and policy settings for Ansible.
3. Bring up DNS, CA and Kerberos, then install least-privilege HBAC, sudo, account, DNS and LDAPS policy. Exercise lifecycle and negative authorization with synthetic identities.
4. Enroll each native client and exercise PAM, NSS, homes, keytabs, bounded offline caching, reboot, revocation and unenrollment. Record results per profile.
5. Capture a full encrypted backup off-host. Restore into an isolated same-profile rebuild and exercise LDAP/TLS, Kerberos, DNS and CA. Keep destructive lifecycle separate from routine refresh.
6. Run repository checks, record package inventory and provenance, and publish acceptance evidence in the repository. Require observations from each claimed runtime profile before marking acceptance complete.

## Container profile and the OpsTend handoff

1. Deploy FreeIPA on a dedicated Linux host, with a pinned official image, mapped user IDs, a private routed service address, approved client CIDRs and DNS-only outbound access.
2. Remove bootstrap credentials after activation. Keep access through an independent console and recover the same private DNS and CA identity with the original volume and hostname.
3. At OpsTend installation default to Directory. Allow a pre-existing FreeIPA endpoint or skip the connection. Hand over the endpoint IP, hostname and CA fingerprint through the trusted provisioning channel.
4. Qualify deployment and backup, renewal and revocation, host enrollment and network restrictions through real systems. Record acceptance for each profile before exposing it as an automatic provisioning choice.
5. For managed OpsTend rollout, preview the selected host, private subnet, client access and off-host backup. Execute through a fenced OpsTend job. Add narrow permissions and readback for each supported user, DNS, host and certificate operation.
