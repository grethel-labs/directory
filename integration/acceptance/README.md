# Disposable acceptance

Use the `drill` environment and an isolated copy of the example. Supply only synthetic credentials. Add one enabled user in both the login and web groups and one disabled user outside both groups. Apply twice and observe the second play recap. On a trusted controller with the pinned collection, run `tests/integration/server.yml` with an inventory that uses the `ipa_server` group and the validated `directory` mapping. Set `acceptance_allowed`, `acceptance_denied` and `acceptance_client` to their synthetic account names and client FQDN. The play checks an HBAC grant and refusal, verified LDAPS user and group visibility, write denial, and private certificate issuance, reissuance and revocation. Scheduled certmonger renewal has a separate runtime gate.

For client qualification, repeat these checks per OS profile. The optional `tests/integration/client.yml` play reboots one enrolled disposable client, verifies its protected host keytab, and checks Kerberos, NSS and PAM account policy. Provide `client-inventory.json` on the manual fixture runner to run it automatically.

1. Enroll a single-use host keytab. Confirm signed client packages, verified CA, NSS output and host TGT. Enroll a second time to check that the host keytab persists.
2. Log in as the allowed user through the target PAM service. Check home ownership and confirm denied user and sudo decisions. Reboot, repeat both decisions and check independent local management.
3. Change an account's group memberships, apply again and verify the online change. Disconnect IPA and exercise offline behavior. Verify that independent recovery can stop and clear cached authorization.
4. Unenroll. Confirm the old host keytab fails against IPA, NSS and PAM use local configuration, and the recovery account still works.

For disaster recovery, record the completed encrypted snapshot identifier, restore the exact snapshot into a fenced guest and repeat health and account authorization. Issue and revoke a synthetic certificate with upstream tools after the restore. See the [operator runbook](../../docs/operations/README.md) for the matching lifecycle.

The manual GitHub Actions workflow uses an independently provisioned, disposable runner. Its fixture must supply the protected synthetic inventory and key references, an isolated VM and independent off-host storage. The workflow runs apply twice, health, authorization checks and backup. Where a separate fenced restore guest is available, pass its configuration with the observed full snapshot ID to `tests/recovery/verify-restore.sh RESTORE_CONFIG ISOLATED_FQDN`.
