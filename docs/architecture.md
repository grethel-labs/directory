# Architecture

![Private directory topology](diagrams/architecture.svg)

The [PlantUML source](diagrams/architecture.puml) describes the target topology. The connector initiates static WireGuard independently of SSO and proxies declared authentik web routes. Only workstation streaming is exposed to explicitly authorized NetBird peers. Both VPNs exclude home LAN routes.

FreeIPA is a dedicated private Proxmox guest for Linux identity, Kerberos, DNS and Dogtag CA. Internal DNS and the IPA CA are separate from public DNS and ACME DNS-01. Authentik reaches IPA only over verified LDAPS. Recovery uses independent console, SSH and encrypted off-host storage. See the [port and source matrix](operations/README.md#private-flows).
