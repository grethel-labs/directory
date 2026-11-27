# Workstation enrollment handoff

Directory owns the IPA host principal and its internal DNS records. Workstation owns guest provisioning and local recovery access. Exchange the expected guest FQDN, static IP, IPA realm and DNS zone through private inventory. Transfer the IPA CA and its verified SHA-256 fingerprint through the management path. Provision a temporary host-scoped keytab for each client and remove the bootstrap copy after enrollment.

Run the [native enrollment procedure](../../docs/operations/README.md#accounts-enrollment-and-retirement) on the configured profile and check the [support matrix](../../docs/support-matrix.md). NetBird and authentik sessions are separate from Linux PAM and Kerberos sessions.
