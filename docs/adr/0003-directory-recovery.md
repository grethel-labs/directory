# 0003. Independent directory recovery

Capture an offline full-server ipa-backup from the sole CA/DNS master and transfer it in an encrypted Restic snapshot to independent, off-host storage. Preserve the original RPM inventory with the snapshot. Protect the backup repository password, Directory Manager password and recovery SSH identity independently of IPA, authentik and both SSO and VPN. A restore drill uses a disposable private guest with the original hostname, address, role topology and package versions. Qualify the restored directory, DNS and CA and confirm usable credentials before accepting the recovery path.

Use separately scoped, offline SSH and root console recovery credentials. Retention and repository delete privileges belong to a separate backup custodian.

[Upstream disaster recovery requirements](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html-single/preparing_for_disaster_recovery_with_identity_management/index).
