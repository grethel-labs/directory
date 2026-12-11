# Directory threat model

IPA controls Linux login, host and service keys, private DNS and the private CA. Host and service keytabs, the Directory Manager password and backup archives can grant realm-wide access. Workstation01, identity01, ipa01, the provisioning controller and backup storage have separate trust boundaries.

| Threat | Control and qualification |
| --- | --- |
| Public exposure or routing into the home LAN | Private VM bridge and source-scoped network policy. Neither VPN advertises the home LAN. Verify denied paths from outside each permitted source. |
| DNS or CA substitution | Delegate a private subdomain with matching forward and reverse records. Pin the IPA CA out of band, require hostnames and TLS verification, and constrain dynamic updates to host principals. |
| Abuse of identity synchronization | Give authentik a dedicated read-only bind. Restrict its inherited LDAP reads to the search bases, eligible users, the entitlement group and mapped attributes. Set the global LDAP password grace limit to zero, review group policy overrides, verify directory writes are denied and disable password writeback in authentik. |
| Leaked bootstrap, enrollment or recovery material | Restrict runtime references and permissions, disable Ansible change disclosure, use temporary Kerberos caches or one-time enrollment, and retain only host-owned keytabs. |
| Compromised or offline client | Bound SSSD offline authorization, remove host and user eligibility centrally, and use independent local access to evict cached credentials for immediate offline containment. |
| Privilege escalation through default IPA policy | Create explicit host-scoped HBAC and sudo policy and disable allow_all after installing and checking an allow rule. Keep independent console access. |
| Backup exfiltration, loss or extortion | Encrypt off-host, use separate backup credentials and deletion authority, and rehearse restore in a fenced network. |
