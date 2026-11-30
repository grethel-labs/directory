# Authentik LDAPS handoff

Identity owns the authentik LDAP source. Directory provisions a dedicated `authentik-sync` system account when `secrets.ldaps_bind` is supplied. Its explicit role grants read, search and compare for the listed synchronization attributes. The role restricts inherited read rights to entitled, enabled users, the exact synchronization and application group entries, and the search bases. Verify visibility and write denial with the exact bind before enabling the source.

| Setting | Value for the example domain |
| --- | --- |
| Server URI | `ldaps://ipa01.ipa.lab.test:636` |
| TLS verification certificate | IPA CA from the protected management handoff, checked against the published SHA-256 DER fingerprint |
| StartTLS and SNI | Disable StartTLS and enable server URI SNI verification for LDAPS |
| Base DN | `dc=ipa,dc=lab,dc=test` |
| Bind DN | `uid=authentik-sync,cn=sysaccounts,cn=etc,dc=ipa,dc=lab,dc=test` |
| Additional User DN | `cn=users,cn=accounts` |
| Additional Group DN | `cn=groups,cn=accounts` |
| User filter in Identity | `(&(objectClass=posixAccount)(ipaUniqueID=*)(uid=*)(cn=*)(mail=*)(memberOf=cn=directory-web,cn=groups,cn=accounts,dc=ipa,dc=lab,dc=test))`. The bind ACL excludes accounts with `nsAccountLock=TRUE`. |
| Group filter in Identity | `(&(objectClass=groupOfNames)(ipaUniqueID=*)(|(cn=identity-netbird)(cn=identity-wiki)))` for the declared example apps. Identity checks visibility of `directory-web` separately. |
| Mappings | `uid` username, `cn` name, `mail` email, `ipaUniqueID` stable object identity, `member` group membership matched to `distinguishedName` |
| Passwords | Disable password writeback and internal password updates. User authentication uses an LDAPS user bind. The managed IPA global policy rejects expired passwords on LDAP binds. Apply the same grace limit to any custom group policy covering web users. |

Set `policy.users[].mail` for an account intended to synchronize, or maintain its existing `mail` attribute in IPA. Omitting `mail` leaves existing IPA values under their current management. Accounts without it are outside Identity's user filter.

Declare each shared application entitlement in `policy.web_application_groups` with the same name Identity configures. Its direct members must be in `policy.web_members`. Clear a retiring group's members before removing it from the manifest. Removing its declaration withdraws bind visibility and leaves the IPA group object available for independent retirement. These groups grant application admission only. Restrict TCP 636 to the identity host.

## Joint disposable acceptance

1. Use distinct isolated Directory and Identity guests. Pass the pinned CA and its independently reviewed DER digest to Identity as `directory.caCertificateSha256`. Transfer the exact synchronization bind password through the protected runtime reference.
2. Apply Directory with synthetic users who have `mail`, a shared eligibility group and the exact application groups configured by Identity. Run the Directory authorization and account lifecycle plays. Record scoped reads, write refusal, wrong CA and wrong hostname refusal, password expiry and lockout.
3. Apply the pinned Identity checkout and run its `bin/service health --config PATH --format json` on identity01. Require observed success from the deployed authentik worker, including an exact bind, TLS trust and app group probe. Run a synchronization from the installed LDAP source and verify the resulting immutable user links and group memberships in authentik. Use the fixture's real restricted application entry point to verify admission for the entitled account and denial for the ineligible account using fresh sessions.
4. Remove one direct application entitlement and check new admission after synchronization. Disable a different synthetic account and verify loss of LDAP discovery, password authentication and new admission. Test current and old LDAP passwords after Kerberos rotation, expired-password refusal and lockout followed by administrative unlock. Revoke existing sessions through their respective service operators and verify the retraction separately. Restore the synthetic state and record the Directory and Identity revisions and redacted outcomes.

[Authentik upstream FreeIPA source](https://main.goauthentik.io/users-sources/sources/directory-sync/freeipa/).
[Directory Server access-control reference](https://docs.redhat.com/en/documentation/red_hat_directory_server/12/html-single/managing_access_control/index).
