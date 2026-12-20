# OpsTend integration

The local Platform RC2 proposal defines typed directory handoff fields for the Kerberos realm, private DNS, verified LDAPS and protected CA and enrollment references. Directory owns service observations. Platform owns the proposed contract, dependencies and approval binding. OpsTend owns its executor and compatibility guardrails.

The service CLI preserves the proposed exit codes for success, invalid input, not implemented and unsupported. Runtime failures use the directory-local code documented in the [service contract](../../docs/contract.md). Registering directory mutations with either orchestrator requires coordination on targets, revisions, receipts and checkpoint reconciliation.

Directory precedes identity and workstation enrollment. Private routing, time, upstream DNS and independent recovery are its bootstrap dependencies. Neither authentik nor NetBird login is a bootstrap dependency.

Platform revision `098ca9a` accepts one private IPv4 resolver and the `ipa-host-keytab` enrollment mechanism. An offline check validated a synthetic Directory handoff-v2 against the sibling schemas using the exact example app groups, an independent CA fingerprint field, and credential references. The validation rejected an empty resolver list and an undeclared enrollment mechanism. A second resolver needs its own reachable listener and observed DNS evidence.

The checked handoff carried `unknown` readiness checks and synthetic revision and target digests. Platform still needs authenticated observations bound to the reviewed deployment target and a combined authentik and FreeIPA acceptance run. See `contracts/README.md`, `schemas/handoff.schema.json` and the Directory output definition in `schemas/environment.schema.json` in the Platform checkout.

The Directory owner schema accepts the real routed workstation address when its reviewed private CIDR appears in `client_reverse_subnets`. An offline check used the tracked `/30` candidate and Ubuntu profile from Platform `b5d7084`. Its existing projection sends the routed address without this new field. A Platform owner projection can use the workstation network's IPv4 CIDR after updating its Directory pin. The installed routing, resolver delegation and authenticated enrollment observations still gate readiness. [Workstation handoff](../workstation/README.md).

The pinned FreeIPA client passes an OTP to a child process argument, including through interactive password prompting. The protected keytab flow keeps enrollment material out of process arguments. [FreeIPA client installer source](https://github.com/freeipa/freeipa/blob/release-4-13-4/ipaclient/install/client.py).

## Private provider in OpsTend

An OpsTend build with the Directory integration selects Grethel Labs Directory in the first-start form. Select your own FreeIPA provider or continue without one in the same form. In a declarative install set `setup.admin.directory` to `directory`, `own` or `disabled`. A joining node inherits the fleet choice.

Deploy the [Podman profile](../../deploy/container.md) or [dedicated VM](../../deploy/README.md), then copy the public CA certificate through the trusted management channel. With the Podman profile, generate a JSON fragment using `bin/container handoff --config local/container.toml --ca-file /etc/opstend/directory-ca.pem`. Merge the settings into `/etc/opstend/opstend.yaml` on each controller that can take the lead:

```yaml
directory:
  hostname: ipa01.ipa.lab.test
  address: 10.20.30.10
  ca_file: /etc/opstend/directory-ca.pem
  ca_sha256: "<lowercase colon-free SHA-256 fingerprint of the trusted CA>"
```

OpsTend connects to the configured private IP, verifies the FreeIPA hostname and CA, and reports the connection under System services. A node outside the Directory's network reaches it through the OpsTend VPN hub, which opens passages for HTTPS, LDAP(S), Kerberos and DNS (TCP and UDP).

OpsTend then works with its own FreeIPA account, `opstend`, made once from System services with **Make OpsTend's account**. An administrator signs in for that one task. OpsTend never keeps the administrator's password. It keeps only the `opstend` account's password, sealed, and replaces it every 30 days. The account's role lets it read the inventory, keep DNS records in the Directory's zone, enroll and remove hosts, and manage people and groups. It cannot change `admin`, the `admins` group or itself. The older `username` and `password_file` settings still work for a read-only account but are not needed any more.

With that account OpsTend:

- keeps names for nodes and published services in the Directory's DNS zone, and lets every node resolve that zone through the Directory;
- enrolls nodes in the realm as a job that asks a person first, with a one-time password the node uses once;
- leaves people and groups to the Directory panel below, which has an account of its own;
- raises an incident when the Directory stops answering, and lets its assistant read the Directory's state.

The system services page still opens the FreeIPA interface for everything else, including certificate issuance and revocation. A failed or truncated inventory read is shown as unknown. OpsTend keeps its own cluster trust and its independent local emergency account, so signing in to OpsTend never depends on the Directory. Backups stay with this project's `bin/service backup` while the Directory runs on a host OpsTend does not run. See [the OpsTend Directory guide](https://github.com/grethel-labs/opstend/blob/main/docs/managed-directory.md).

## Directory panel

The Directory appears in the OpsTend web app through OpsTend's panel standard (panel v1), with no Directory code in OpsTend. FreeIPA runs on its own host, which OpsTend does not run. A small container application, `directory-panel`, runs next to it. Its [adapter](adapter.yaml) declares the panel pages and the actions behind them. Each action is one command in the container (`directory-panel <action>`). It reads its input as JSON on stdin and prints one JSON document: `{"format": 1, "data": ...}`, `{"format": 1, "effect": "..."}` for a job preview (`OPSTEND_PREVIEW=1`), or `{"format": 1, "error": "..."}` with exit code 1. It writes nothing to stderr.

| Page | What it shows | What can be done there |
| --- | --- | --- |
| Overview | realm, server, FreeIPA version, numbers of people, groups, hosts and DNS records, expiry of the CA certificate, replication topology in order | — |
| People | user name, name, email, locked, direct groups | lock, unlock, add a person, reset a password (operator) |
| Groups | name, description, number of direct members, people, nested groups | add or remove a person (operator), add a group (admin) |
| DNS | zone, name, type and value of every record; records OpsTend made are marked | — |
| Hosts | host name, enrolled (has a keytab), waiting for enrollment (one-time password set), operating system | add a host (operator; a one-time password for the machine, shown once), remove a host (operator) |

**How a person gets in.** *Add a person* and *Reset the password* hand out either a **start
password** (the default) or a **setup link**, shown once in the result of the job and never
stored or logged. The form can choose the other way; the settings of the adapter choose the
default.

| Setting | Variable | Default | Meaning |
| --- | --- | --- | --- |
| `default_delivery` | `DIRECTORY_PANEL_DEFAULT_DELIVERY` | `password` | `password` or `link`: what the form offers first |
| `link_hours` | `DIRECTORY_PANEL_LINK_HOURS` | `72` | how long a setup link is valid |
| `start_password_hours` | `DIRECTORY_PANEL_START_PASSWORD_HOURS` | `0` | how long a start password is valid; 0 until it is changed |
| `sign_in_url` | `DIRECTORY_PANEL_SIGN_IN_URL` | | `https://<sign-in name>` of the identity service; a link needs it |

FreeIPA marks a password an administrator set as expired. The identity service
([identity](https://github.com/grethel-labs/identity)) then makes the person choose a new
password before the second factor, as the person's own change checked by FreeIPA's password
policy, so the new password is not expired. The link is
`<sign-in address>/if/flow/opstend-set-password/?uid=<name>&code=<start password>`: it
carries the start password, so it is used up with the first change and a reset (a new start
password) ends every earlier link. A deadline is written into the person's entry as
`userClass` `opstend-until=<UTC>;issued=<UTC>`, which the identity service reads; after it
the start password and the link are refused. The address of a link can end up in the log of
a web server in front of the sign-in; the link is valid once and for a limited time.

**What account it gets.** The adapter uses the Directory slot with `scope: manage`, which a person approves in the install preview. OpsTend then makes a FreeIPA user `opstend-<application>`. Its role `OpsTend <application>` holds the privileges *User Administrators* and *Group Administrators*, read access to DNS and hosts, and the right to add and remove hosts that join (*OpsTend applications: add and remove hosts*). OpsTend gives the container these variables:

| Variable | Value |
| --- | --- |
| `OPSTEND_DIRECTORY_URL` | `https://<directory host>/ipa`, the JSON-RPC address |
| `OPSTEND_DIRECTORY_CA_FILE` | the Directory's CA (PEM), used to verify the TLS certificate |
| `OPSTEND_DIRECTORY_BIND_DN` | `uid=opstend-<application>,cn=users,cn=accounts,<base>`; the panel signs in as its `uid` |
| `OPSTEND_DIRECTORY_TOKEN` | that user's password |
| `OPSTEND_DIRECTORY_BASE_DN` | the base DN |

The panel signs in at `/ipa/session/login_password` and calls `/ipa/session/json` with API version 2.254 (FreeIPA 4.12.0), which FreeIPA 4.12 and 4.13 accept. When a session has ended it signs in once more and repeats the call; a second refusal is an error. It never disables certificate verification. An `ldaps://` address (scope `read`) is refused with a message that names `scope manage`.

**Rules the panel keeps.**

- A new person gets FreeIPA's random first password (`user_add --random`). The password is returned only in the result key `password`, which the adapter marks `secret`, so OpsTend shows it once and never stores it. It never appears in a preview, an error or a log. FreeIPA asks the person for a new password at the first sign-in.
- The panel refuses to lock its own account, `admin` or OpsTend's own account `opstend`, both in the preview and when run.
- The panel does not change who holds rights in the Directory. It refuses to add a person to or remove a person from `admins`, `trust admins`, `editors` and `opstend-applications` (whose role carries the panel's own privileges), any group inside one of them (directly or nested), and any group that holds a FreeIPA role, directly or through a group it is in. It refuses to reset the password of anyone who is in such a group or holds a role, and of its own account, `admin` and `opstend`. The preview reads the group or person from the Directory and shows the refusal; the run checks again right before the change. Such changes are made in FreeIPA itself.
- After every lock, unlock and membership change the panel reads the person or group back. If the Directory answered but did not carry the change out, the action fails and says so.
- Existing group names with spaces work for membership changes; a new group still gets a name without spaces.
- A refusal by FreeIPA (missing privilege, a taken user name, a missing group) is shown in FreeIPA's own words, with exit code 1. Locking a person who is already locked, or adding a member who is already there, succeeds with `"changed": false`.
- Tables stop at 2000 rows, and lists in a cell stop at 20 names. The facts at the top of each page give the full count and say whether the list was cut. When FreeIPA's own search limit cuts a count, the list is also reported as cut.
- A record counts as made by OpsTend when its name has the TXT record `made-by=opstend`. Its other records are marked too.

**Image.** `ghcr.io/grethel-labs/directory-panel:<version>` for linux/amd64 and linux/arm64. It is built from [panel/Containerfile](../../panel/Containerfile) and runs as user 10001 on a read-only root file system. It has no port: the service only waits (`directory-panel idle`) and OpsTend runs the actions in it. Its check is the command `directory-panel --version` in the running container, which needs no Directory, so the panel can pass a sandbox. A release pushes the image, signs it with cosign and attaches its SBOM and build provenance. Pull requests build and start it for both architectures without pushing.

**Development.** In `panel/`, `uv sync --locked`, then `uv run pytest`, `uv run ruff check .` and `uv run mypy`. The tests run every action against a fake FreeIPA JSON-RPC server (`panel/tests/fake_ipa.py`). They also check that the adapter declares exactly the actions, roles, secret keys and input schemas of the code, and that every panel text has a German translation. CI also runs OpsTend's `opstend panel check` on the adapter once OpsTend's main branch has it. Until then the step is skipped and says so.

**Hosts for machines that join.** `host-add` makes a host entry with `ipa host-add --random --force` and shows the one-time password once (secret field `otp`); the machine joins with `ipa-client-install --password`. `host-remove` deletes the entry again (`host_del`, read back with `host_show`). The panel refuses to remove the Directory server it talks to. FreeIPA itself refuses to delete one of its servers. Both need the permissions *System: Add Hosts*, *System: Remove Hosts* and *System: Manage Host Enrollment Password*, which OpsTend's role for `scope: manage` holds through the privilege *OpsTend applications: add and remove hosts* (grethel-labs/opstend#401; an existing Directory gets it when *Make OpsTend's account* runs once more). Without them FreeIPA's refusal is shown in its own words.
