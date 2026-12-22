"""Generate and bootstrap a private, persistent FreeIPA Podman Quadlet."""

import argparse
import hashlib
import ipaddress
import json
import platform
import re
import ssl
import subprocess
import sys
import tomllib
from pathlib import Path

from directory.cli import (
    PRIVATE,
    InvalidConfig,
    private_ip,
    protected_file,
    reverse_zone,
)

# Our unchanged copy: quay.io removes superseded digests. Source and index digest are in
# config/freeipa-image.json.
IMAGE = "ghcr.io/grethel-labs/directory-freeipa"
IMAGES = {
    "x86_64": "37504b9c08c99b736ffd9e4ead0feef1e212af7cd214ed1b0f64ce79fcb38305",
    "aarch64": "92ca557f03723b9127eaa04da1588df587a958d7fc0ce51188c02b60f9addd9e",
}
SECRET = "directory-ipa-bootstrap"
VOLUME = "directory-ipa-data"
NAME = "directory-ipa"
BRIDGE = "gl-directory"
TCP = "53, 80, 88, 389, 443, 464, 636"
UDP = "53, 88, 464"
FIREWALL = "/etc/containers/systemd/directory-ipa.nft"
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
DOMAIN = re.compile(rf"(?:{LABEL}\.)+(?:test|internal|home\.arpa)\Z")


def settings(path):
    if path.stat().st_size > 8192:
        raise InvalidConfig
    with path.open("rb") as source:
        conf = tomllib.load(source)
    if set(conf) != {
        "domain",
        "hostname",
        "address",
        "subnet",
        "forwarders",
        "client_networks",
    }:
        raise InvalidConfig
    domain, host = conf["domain"], conf["hostname"]
    if (
        not isinstance(domain, str)
        or not DOMAIN.fullmatch(domain)
        or len(domain) > 189
        or not isinstance(host, str)
        or not host.endswith("." + domain)
        or not re.fullmatch(LABEL, host.removesuffix("." + domain))
    ):
        raise InvalidConfig
    if not isinstance(conf["address"], str) or not isinstance(conf["subnet"], str):
        raise InvalidConfig
    address = private_ip(conf["address"])
    subnet = ipaddress.IPv4Network(conf["subnet"])
    if (
        subnet.prefixlen not in (8, 16, 24)
        or not subnet.network_address + 1 < address < subnet.broadcast_address
        or not any(subnet.subnet_of(block) for block in PRIVATE)
    ):
        raise InvalidConfig
    resolvers = conf["forwarders"]
    if (
        not isinstance(resolvers, list)
        or not 1 <= len(resolvers) <= 4
        or any(
            not isinstance(server, str) or private_ip(server) in subnet
            for server in resolvers
        )
        or len(set(resolvers)) != len(resolvers)
    ):
        raise InvalidConfig
    clients = conf["client_networks"]
    if not isinstance(clients, list) or len(clients) > 16:
        raise InvalidConfig
    for target in clients:
        if not isinstance(target, str):
            raise InvalidConfig
        client = ipaddress.IPv4Network(target)
        if client.overlaps(subnet) or not any(
            client.subnet_of(block) for block in PRIVATE
        ):
            raise InvalidConfig
    return conf


def image_reference():
    machine = {"arm64": "aarch64", "amd64": "x86_64"}.get(
        platform.machine(), platform.machine()
    )
    if machine not in IMAGES:
        raise InvalidConfig
    return f"{IMAGE}@sha256:{IMAGES[machine]}"


def quadlet(conf, bootstrap=False):
    image = image_reference()
    address = conf["address"]
    host = conf["hostname"]
    lines = [
        "[Unit]",
        "Description=Grethel Labs Directory (FreeIPA)",
        "Wants=network-online.target",
        "After=network-online.target",
        "",
        "[Container]",
        f"Image={image}",
        f"ContainerName={NAME}",
        f"HostName={host}",
        "Network=directory-ipa.network",
        f"IP={address}",
        f"AddHost={host}:{address}",
        "ReadOnly=true",
        f"Volume={VOLUME}:/data:Z",
        "Environment=IPA_SERVER_IP=no-update",
        "PodmanArgs=--systemd=always --userns=auto:size=65536 --pids-limit=2048 --hosts-file=none",
        "HealthCmd=ipactl status",
        "HealthInterval=30s",
        "HealthTimeout=15s",
        "HealthStartPeriod=10m",
    ]
    resolvers = conf["forwarders"] if bootstrap else ["127.0.0.1"]
    lines.extend(f"DNS={resolver}" for resolver in resolvers)
    if bootstrap:
        lines.append(
            f"Secret={SECRET},target=/data/ipa-server-install-options,mode=0400"
        )
    restart = "no" if bootstrap else "on-failure"
    preflight = [f"ExecStartPre=/usr/sbin/nft -f {FIREWALL}"]
    if not bootstrap:
        preflight.append(f"ExecStartPre=/usr/bin/podman volume exists {VOLUME}")
    lines.extend(
        [
            "",
            "[Service]",
            *preflight,
            "TimeoutStartSec=1800",
            f"Restart={restart}",
            "RestartSec=10",
            "",
            "[Install]",
            "WantedBy=multi-user.target",
        ]
    )
    return "\n".join(lines) + "\n"


def network(conf):
    subnet = ipaddress.IPv4Network(conf["subnet"])
    return (
        # Podman 5.4 has no InterfaceName= key.
        f"[Network]\nPodmanArgs=--interface-name={BRIDGE}\nDisableDNS=true\n"
        f"Subnet={subnet}\nGateway={subnet.network_address + 1}\n"
    )


def firewall(conf):
    address = conf["address"]
    resolvers = ", ".join(sorted(set(conf["forwarders"])))
    clients = ", ".join(sorted(set(conf["client_networks"])))
    inbound = ""
    if clients:
        inbound = (
            f'    oifname "{BRIDGE}" ip saddr {{ {clients} }} ip daddr {address} '
            f"tcp dport {{ {TCP} }} accept\n"
            f'    oifname "{BRIDGE}" ip saddr {{ {clients} }} ip daddr {address} '
            f"udp dport {{ {UDP} }} accept\n"
        )
    return f"""destroy table inet grethel_directory

table inet grethel_directory {{
  chain input {{
    type filter hook input priority -10; policy accept;
    iifname "{BRIDGE}" ct state established,related accept
    iifname "{BRIDGE}" ip saddr {address} ip daddr {{ {resolvers} }} udp dport 53 accept
    iifname "{BRIDGE}" ip saddr {address} ip daddr {{ {resolvers} }} tcp dport 53 accept
    iifname "{BRIDGE}" drop
  }}
  chain forward {{
    type filter hook forward priority -10; policy accept;
    iifname "{BRIDGE}" ct state established,related accept
    oifname "{BRIDGE}" ct state established,related accept
    iifname "{BRIDGE}" ip saddr {address} ip daddr {{ {resolvers} }} udp dport 53 accept
    iifname "{BRIDGE}" ip saddr {address} ip daddr {{ {resolvers} }} tcp dport 53 accept
{inbound}    iifname "{BRIDGE}" drop
    oifname "{BRIDGE}" drop
  }}
}}
"""


def install_options(conf, admin_file, manager_file):
    paths = (admin_file, manager_file)
    for path in paths:
        protected_file(str(path))
        if path.stat().st_size > 256:
            raise InvalidConfig
    admin, manager = (path.read_text(encoding="ascii").rstrip("\n") for path in paths)
    # With 64 characters the CA setup fails (PKCS#12 import of the RA certificate).
    # 48 is the longest length that was installed successfully.
    if admin == manager or any(
        not re.fullmatch(r"[a-zA-Z0-9_+-]{24,48}", p) for p in (admin, manager)
    ):
        raise InvalidConfig
    domain = conf["domain"]
    subnet = ipaddress.IPv4Network(conf["subnet"])
    options = [
        "--unattended",
        "--no-ntp",
        "--setup-dns",
        f"--realm={domain.upper()}",
        f"--domain={domain}",
        f"--ip-address={conf['address']}",
        f"--reverse-zone={reverse_zone(subnet)}",
        "--forward-policy=only",
        *[f"--forwarder={ip}" for ip in conf["forwarders"]],
        f"--admin-password={admin}",
        f"--ds-password={manager}",
    ]
    return ("\n".join(options) + "\n").encode("ascii")


def store_bootstrap(conf, admin_file, manager_file):
    return (
        subprocess.run(
            ["podman", "secret", "create", SECRET, "-"],
            input=install_options(conf, admin_file, manager_file),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        ).returncode
        == 0
    )


def handoff(conf, ca_file):
    with ca_file.open(encoding="ascii") as source:
        pem = source.read(32769)
    if (
        len(pem) > 32768
        or pem.count("-----BEGIN CERTIFICATE-----") != 1
        or pem.count("-----END CERTIFICATE-----") != 1
    ):
        raise InvalidConfig
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem.strip())).hexdigest()
    return {
        "directory": {
            "hostname": conf["hostname"],
            "address": conf["address"],
            "ca_file": str(ca_file.resolve()),
            "ca_sha256": fingerprint,
        }
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("render", "bootstrap-secret", "handoff"):
        command = sub.add_parser(name)
        command.add_argument("--config", type=Path, required=True)
        if name == "render":
            mode = command.add_mutually_exclusive_group()
            mode.add_argument("--bootstrap", action="store_true")
            mode.add_argument("--network", action="store_true")
            mode.add_argument("--firewall", action="store_true")
        elif name == "handoff":
            command.add_argument("--ca-file", type=Path, required=True)
        else:
            command.add_argument("--admin-file", type=Path, required=True)
            command.add_argument("--manager-file", type=Path, required=True)
    args = parser.parse_args()
    try:
        conf = settings(args.config)
        if args.command == "render":
            rendered = (
                network(conf)
                if args.network
                else firewall(conf)
                if args.firewall
                else quadlet(conf, args.bootstrap)
            )
            print(rendered, end="")
            return 0
        if args.command == "handoff":
            print(json.dumps(handoff(conf, args.ca_file), indent=2))
            return 0
        ok = store_bootstrap(conf, args.admin_file, args.manager_file)
    except (OSError, ValueError):
        print(
            json.dumps({"result": "invalid_configuration_or_local_io_failure"}),
            file=sys.stderr,
        )
        return 2
    print(json.dumps({"result": "created" if ok else "podman_refused"}))
    return 0 if ok else 5
