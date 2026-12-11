# Directory operations

## Private flows

| Source | Destination | Ports and purpose |
| --- | --- | --- |
| Independent management host | ipa01, enrolled guests | TCP 22 with pinned host keys and local SSH accounts. |
| Explicit Linux clients | ipa01 | TCP/UDP 53 DNS, TCP/UDP 88 Kerberos, TCP/UDP 464 password changes, TCP 80 IPA CA bootstrap endpoints, TCP 389 GSSAPI LDAP, TCP 443 IPA JSON API and CA. |
| identity01 only | ipa01 | TCP 636 LDAPS with a CA-pinned bind and user authentication. |
| Private resolver | ipa01 | TCP/UDP 53 for the private domain and reverse delegation. |
| ipa01 | Approved DNS forwarders and time sources | TCP/UDP 53 and UDP 123. |
| ipa01 and drill guest | Dedicated off-host storage | TCP 22 SFTP or the configured dedicated SFTP port. |
| Guests | Approved package mirror | TCP 443 or the site-approved port for the distribution’s signed package archive. |

IPA stays on its private bridge. The connector and Traefik carry the web identity service under its separate contract. NetBird streaming policy belongs to the gateway and workstation. Disable public DNS publication, home routes and public NAT for IPA. Private DNS delegation uses both forward and reverse zones. The apply play authorizes each host principal to update only its own A record and uses controller-planned PTR records.

## Private Proxmox provisioning

Use the signed amd64 Rocky image and pin the template, Proxmox baseline and provider from the [artifact manifest](../../config/artifacts.json) and module lock. Set `private_bridge` to the actual Proxmox bridge device. Set `private_vlan_id` for an access VLAN on a VLAN-aware bridge. A dedicated untagged bridge can omit the VLAN field. List only the individual authorized source addresses in `sources`, including the routed workstation address in `ipa_client` and identity01 in `ldaps`. The control plane must send the original source addresses through the private router for these grants to match.

For disposable PVE acceptance, preassign an unused VM ID and private network on an isolated node or lab partition. Establish the private network boundary before cloning. Verify the API host and CA and use a temporary runtime token scoped to the agreed fixture resources. Keep the approved plan and state in protected fixture storage. Inspect the proposed VM, Cloud-init settings, bridge, VLAN and firewall rules before applying the saved plan. Prove the active VM and firewall settings through PVE, wait for Cloud-init, and verify pinned guest SSH, the static address and approved gateway from an independent management endpoint. Check each declared ingress role and reject an unlisted test source. Run OpenTofu plan again for zero drift and the Directory apply and health checks against the provisioned guest. Record PVE and template provenance and clean up the guest through the fixture operator's dedicated VM custody.

[BPG Proxmox VM resource](https://github.com/bpg/terraform-provider-proxmox/blob/v0.124.0/docs/resources/virtual_environment_vm.md).

## Accounts, enrollment and retirement

Apply reconciles named users and their enabled state. Removing a user from YAML leaves the directory account present. Disable the account and remove its access group memberships before deleting its configuration. Set initial passwords via the upstream `ipa passwd USER` terminal prompt, then have the user change the temporary password. IPA groups determine Linux login, web eligibility and a single sudo permission to query whether SSSD is active. HBAC enables `login` and `sshd` only on declared clients. Set `desktop_pam_service` to the guest’s actual LightDM, GDM or SDDM PAM service when using graphical login and verify that login in the profile drill.

Apply sets the global LDAP password grace limit to zero. Change an expired or administratively reset password through a Kerberos password change on an enrolled client. Review every group password policy that applies to web users and set its grace limit to zero as well. Group policies can override the global limit. [FreeIPA LDAP grace-period policy](https://freeipa.readthedocs.io/en/ipa-4-11/designs/ldap_grace_period.html).

The server play creates the host principal and its forward and reverse records. From an independent administration session, use a private Kerberos cache and `kinit admin` with its terminal prompt. Confirm `ipa host-show CLIENT_FQDN` reports the expected host without an existing keytab. Create a private, per-enrollment path with `umask 077` and run `ipa-getkeytab -s IPA_FQDN -p host/CLIENT_FQDN -k PROTECTED_NEW_FILE`. This generates keys only for that host. Transfer the resulting file using the controller’s protected credential mechanism. Keep the validity window short by issuing immediately before use and disabling the host if enrollment is abandoned. The keytab is a scoped bootstrap credential and issuance changes existing keys, so an already joined client needs an explicit recovery decision. Destroy the admin Kerberos cache afterward.

Distribute the IPA CA from the trusted management console or pinned SSH channel. Verify its SHA-256 DER fingerprint independently with `openssl x509 -in ipa-ca.crt -noout -fingerprint -sha256`. Put the lower-case, colon-free fingerprint and certificate path in `ca`. Verify the client resolves IPA and remains time synchronized. With systemd-resolved, associate a route-only domain such as `~ipa.lab.test` with the link that can reach the approved IPA DNS resolver. Use `bin/service enroll --config local/site.yaml --target CLIENT_FQDN --format json`. The play checks the CA fingerprint again on the guest, installs native client packages, enrolls with an isolated host keytab, removes remote staging, bounds SSSD offline use and checks NSS. Delete the controller’s bootstrap copy after success.

Keep a local console and SSH recovery account with a separate key and locally authorized sudo. Test it with IPA and both VPNs unavailable. To retire, use `bin/service unenroll --config local/site.yaml --target CLIENT_FQDN --format json`. Verify client uninstall, host disable and removal of its managed A and PTR records. Remove the host from the declarative inventory before applying again. For a lost host, promptly disable it centrally with `ipa host-disable CLIENT_FQDN`, revoke separately issued certificates and stop trusting existing sessions. A disconnected SSSD client can authorize with cached policy until cache expiry. For immediate offline containment isolate the host, end local sessions and clear the SSSD cache with independent local access. Preserve needed local files before cache and home cleanup.

For a routed client, confirm the delegated reverse scope and preserve the original address in its retirement manifest until the PTR removal succeeds. Empty zones retain SOA and NS records. Transfer or retire the zone and its external delegation with the private resolver operator after its last client leaves. [Workstation handoff](../../integration/workstation/README.md).

During a disposable recovery drill, confirm the emergency account resolves through `getent -s files passwd RECOVERY_USER`. Sign in at the VM console while Directory Server is stopped and verify the account can restart the authorized service. Check service health, end the console session and remove any temporary drill account and privileges.

## CA and service certificates

The current CA fingerprint is part of the trust handoff to OpsTend and enrolled clients. Keep the CA continuity record with the recovery material. For Podman, use the same FreeIPA certificate management commands through the native interface, or the private FreeIPA web UI.


Use the integrated Dogtag CA under IPA management. Publish the CA certificate and fingerprint over an authenticated configuration channel. Declare managed HTTP or NFS principals under `policy.services` with their owning enrolled host. Set `enabled: false` to disable a declared principal. For a separately managed private service, create its dedicated principal with `ipa service-add SERVICE/FQDN` and grant management only to the service host with `ipa service-add-host SERVICE/FQDN --hosts=FQDN`. On that enrolled host use certmonger’s `ipa-getcert request` with the service principal, exact DNS SAN, explicit profile if required and root-protected private key path. Certmonger tracks renewal. Verify the request state, SAN, chain, lifetime, and service reload during a renewal test. For revocation use `ipa cert-revoke SERIAL --revocation-reason=1` for key compromise, then verify certificate status and rotate the affected private key. Verify consumers’ CRL or OCSP behavior independently. Keep private keys on the owning host. [FreeIPA certificate operations](https://github.com/freeipa/ansible-freeipa/blob/v1.17.0/README-cert.md).

## LDAPS handoff

Use the [LDAPS contract](../../integration/identity/README.md) for authentik configuration and authorization checks.

## Independent backup and restore

Install the pinned Restic binary from [the artifact manifest](../../config/artifacts.json) in `/usr/local/bin/restic`. Configure a dedicated SFTP alias in root-owned mode-0600 `/etc/directory/restic_ssh_config` and cross-check its public host key in `/etc/directory/restic_known_hosts`. Supply `/run/credentials/directory/restic_ssh_key` and `backup.password_file` from protected references. Initialize the encrypted repository out of band with the same verified SSH transport. Use separate deletion and retention custody with independent, tamper-resistant retention.

Run `bin/service backup` in a maintenance window. Full `ipa-backup` takes IPA offline briefly. The play transfers the archive and an RPM version/license inventory to an encrypted off-host snapshot and opens that snapshot before removing the local archive. Record the returned full snapshot ID with the guest OS/image pin. Run `bin/service health` before ending the maintenance window. A successful snapshot receipt verifies the archive transfer, and the separate health check detects any service that failed to restart. Inspect storage for an orphaned root-only archive after an interrupted transfer. Periodically run `restic check --read-data` under independent maintenance custody.

Restore to a freshly built, network-fenced guest with the original FQDN, IP, architecture and OS version. Fence the original guest before activating the restored identity. Use isolated private DNS and allow only the approved recovery controller, package mirror, time and backup storage. Enter `environment: drill` and `backup.snapshot: FULL_ID`. Supply the isolated target name as `--confirm-restore FQDN` when running `bin/service restore`. It verifies snapshot contents, compares critical package versions against the captured inventory and invokes upstream full restore. Test LDAP/TLS, a user Kerberos ticket, DNS, Dogtag issuance/revocation and a client login under the recovered IPA before accepting a drill. Maintain access to the original signed RPM set to handle repository retirement. Recover independent management and backup access first, then verify the restored private DNS and CA before reconnecting authentik and clients. The snapshot captures a point in time. Directory, password, key and certificate changes after that point may require reissuance or reconciliation; a VM snapshot is insufficient as an IPA rollback procedure.

[Upstream IdM restore requirements](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html-single/preparing_for_disaster_recovery_with_identity_management/index).

The restore play allows Dogtag up to five minutes to start during native recovery and removes the runtime override afterward. If IPA reports a successful restore while the required health gate fails, keep both guests fenced. Inspect `ipactl status`, the Dogtag journal and authoritative DNS before accepting the replacement. Red Hat documents [CA startup timeouts after a full backup](https://access.redhat.com/solutions/6820311) and the corresponding service timeout control.
