# Authentik LDAPS handoff

Identity owns the authentik LDAP source. Directory provisions a dedicated `authentik-sync` system account when `secrets.ldaps_bind` is supplied. Its explicit role grants read, search and compare for the listed synchronization attributes. The role restricts inherited read rights to entitled, enabled users, the exact synchronization and application group entries, and the search bases. Verify visibility and write denial with the exact bind before enabling the source.

| Setting | Value for the example domain |
| --- | --- |
| Server URI | `ldaps://ipa01.ipa.lab.test:636` |
| TLS verification certificate | IPA CA from the protected management handoff, checked against the published SHA-256 DER fingerprint |
| StartTLS | Disabled with an LDAPS URI |
| Base DN | `dc=ipa,dc=lab,dc=test` |
| Bind DN | `uid=authentik-sync,cn=sysaccounts,cn=etc,dc=ipa,dc=lab,dc=test` |
| Additional User DN | `cn=users,cn=accounts` |
| Additional Group DN | `cn=groups,cn=accounts` |
| User filter | `(&(objectClass=person)(memberOf=cn=directory-web,cn=groups,cn=accounts,dc=ipa,dc=lab,dc=test)(!(nsAccountLock=TRUE)))` |
| Group filter | `(&(objectClass=groupOfNames)(|(cn=directory-web)(cn=identity-netbird)(cn=identity-wiki)))` for the declared example groups |
| Mappings | `uid` username, `cn` name, `mail` email, `ipaUniqueID` stable object identity, `member` group membership |
| Passwords | Disable password writeback and internal password updates. User authentication uses an LDAPS user bind. The managed IPA global policy rejects expired passwords on LDAP binds. Apply the same grace limit to any custom group policy covering web users. |

Declare each shared application entitlement in `policy.web_application_groups` with the same name Identity configures. Its direct members must be in `policy.web_members`. Clear a retiring group's members before removing it from the manifest. Removing its declaration withdraws bind visibility and leaves the IPA group object available for independent retirement. These groups grant application admission only. Restrict TCP 636 to the identity host. Acceptance tests must exercise the exact TLS trust settings, permitted user and group lookups, ineligible account filtering, rejected write, wrong CA and wrong hostname. Revocation also requires the identity service to revoke existing sessions and synchronize entitlement changes.

[Authentik upstream FreeIPA source](https://main.goauthentik.io/users-sources/sources/directory-sync/freeipa/).
[Directory Server access-control reference](https://docs.redhat.com/en/documentation/red_hat_directory_server/12/html-single/managing_access_control/index).
