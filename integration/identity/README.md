# Authentik LDAPS handoff

Identity owns the authentik LDAP source. Directory provisions a dedicated `authentik-sync` system account when `secrets.ldaps_bind` is supplied. Its explicit role grants read, search and compare for the listed synchronization attributes and has no IPA writes. Stock IPA shared read ACIs can expose additional ordinary directory attributes to authenticated binds. Treat the synchronization filter as application scoping and verify actual visibility with the exact bind before enabling the source.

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
| Group filter | `(&(objectClass=groupOfNames)(cn=directory-web))` |
| Mappings | `uid` username, `cn` name, `mail` email, `ipaUniqueID` stable object identity, `member` group membership |
| Passwords | Disable password writeback and internal password updates. User authentication uses an LDAPS user bind. |

Restrict TCP 636 to the identity host. Acceptance tests must exercise the exact TLS trust settings, permitted user and group lookups, ineligible account filtering, rejected write and wrong CA and wrong hostname. Revocation also requires the identity service to revoke existing sessions and synchronize entitlement changes.

[Authentik upstream FreeIPA source](https://main.goauthentik.io/users-sources/sources/directory-sync/freeipa/).
