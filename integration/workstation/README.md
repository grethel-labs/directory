# Workstation enrollment handoff

Directory owns the IPA host principal and its internal DNS records. Workstation owns guest provisioning and local recovery access. Exchange the expected guest FQDN, static IP, IPA realm and DNS zone through private inventory. Transfer the IPA CA and its verified SHA-256 fingerprint through the management path. Provision a temporary host-scoped keytab for each client and remove the bootstrap copy after enrollment.

For a routed guest, pass its actual private IPv4 address and add its approved CIDR to `client_reverse_subnets`. Octet-aligned ranges delegate an entire reverse zone to IPA. For `/25` through `/30`, delegate or forward each managed host's exact reverse name to IPA. For example, `10.20.70.14` in `10.20.70.12/30` uses `14.70.20.10.in-addr.arpa.` with a PTR at its apex. Coordinate exact delegation separately with the private resolver owner. An inventory entry grants DNS management only. The network owner establishes the routed path and source-scoped IPA flows, and verifies that the observed source is the workstation address.

Run the [native enrollment procedure](../../docs/operations/README.md#accounts-enrollment-and-retirement) on the configured profile and check the [support matrix](../../docs/support-matrix.md). NetBird and authentik sessions are separate from Linux PAM and Kerberos sessions.

[Pinned FreeIPA PTR validation](https://github.com/freeipa/freeipa/blob/release-4-13-4/ipaserver/plugins/dns.py) · [Pinned ansible-freeipa zone actions](https://github.com/freeipa/ansible-freeipa/blob/v1.17.0/README-dnszone.md).
