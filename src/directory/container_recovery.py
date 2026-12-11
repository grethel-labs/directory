"""Encrypted volume recovery for the dedicated FreeIPA Podman profile."""

import argparse
import configparser
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from directory.cli import InvalidConfig, protected_file
from directory.container import NAME, VOLUME, handoff, image_reference, settings

RESTIC = "/usr/local/bin/restic"
BACKUP_TAG = "directory-container-v1"
SNAPSHOT = re.compile(r"[0-9a-f]{64}")
REPOSITORY = re.compile(
    r"sftp:([a-zA-Z0-9][a-zA-Z0-9.-]{0,62}):(/[a-zA-Z0-9_./-]{1,250})"
)
SSH_CONFIG = "/etc/directory/restic_ssh_config"
SSH_KNOWN_HOSTS = "/etc/directory/restic_known_hosts"
SSH_KEY = "/run/credentials/directory/restic_ssh_key"


def command(*args):
    return subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
        env={
            key: value
            for key, value in os.environ.items()
            if not key.startswith("RESTIC_")
            and key not in {"SSH_AUTH_SOCK", "SSH_ASKPASS"}
        },
    )


def output(*args):
    result = command(*args)
    if result.returncode:
        raise RuntimeError
    return result.stdout


def restic_options(repository_file, password_file):
    for path in (repository_file, password_file, SSH_CONFIG, SSH_KNOWN_HOSTS, SSH_KEY):
        protected_file(str(path))
    with repository_file.open(encoding="ascii") as source:
        match = REPOSITORY.fullmatch(source.read(512).strip())
    if not match or ".." in Path(match[2]).parts:
        raise InvalidConfig
    if not output(RESTIC, "version").startswith("restic 0.20.0 "):
        raise InvalidConfig
    transport = (
        f"ssh -F {SSH_CONFIG} -o BatchMode=yes -o StrictHostKeyChecking=yes "
        f"-o UserKnownHostsFile={SSH_KNOWN_HOSTS} -o GlobalKnownHostsFile=/dev/null "
        f"-o IdentitiesOnly=yes -o ForwardAgent=no -i {SSH_KEY} {match[1]} -s sftp"
    )
    return (
        RESTIC,
        "--repository-file",
        str(repository_file),
        "--password-file",
        str(password_file),
        "-o",
        "sftp.command=" + transport,
    )


def mapping(path):
    ranges = [
        line.split(":")
        for line in Path(path).read_text().splitlines()
        if line.startswith("containers:")
    ]
    if len(ranges) != 1 or len(ranges[0]) != 3:
        raise InvalidConfig
    _, start, size = ranges[0]
    if not start.isdecimal() or int(start) == 0 or size != "65536":
        raise InvalidConfig
    return int(start)


def volume_path():
    path = Path(
        output(
            "podman", "volume", "inspect", "--format", "{{.Mountpoint}}", VOLUME
        ).strip()
    )
    if (
        path.parts[-2:] != (VOLUME, "_data")
        or path != path.resolve(strict=True)
        or not path.is_dir()
    ):
        raise InvalidConfig
    return path


def require_stopped():
    state = output(
        "systemctl", "show", "--property=ActiveState", "--value", f"{NAME}.service"
    )
    # Quadlet removes its stopped container. The absence check also catches manual runs.
    if (
        state.strip() not in {"inactive", "failed"}
        or command("podman", "container", "exists", NAME).returncode != 1
    ):
        raise InvalidConfig


def tags(conf, ca, uid, gid):
    return {
        BACKUP_TAG,
        "ca=" + ca,
        "ip=" + conf["address"],
        "image=" + image_reference().split("@")[1],
        f"uid={uid}",
        f"gid={gid}",
    }


def volume_identity(path, conf):
    settings_file = path / "etc/ipa/default.conf"
    ca = path / "etc/ipa/ca.crt"
    for file in (settings_file, ca):
        if file != file.resolve(strict=True) or not file.is_file():
            raise InvalidConfig
    identity = configparser.ConfigParser(interpolation=None)
    identity.read(settings_file)
    if any(
        identity.get("global", key, fallback="") != value
        for key, value in (
            ("host", conf["hostname"]),
            ("domain", conf["domain"]),
            ("realm", conf["domain"].upper()),
        )
    ):
        raise InvalidConfig
    return handoff(conf, ca)["directory"]["ca_sha256"]


def verify_snapshot(restic, conf, snapshot_id, expected_tags):
    if not SNAPSHOT.fullmatch(snapshot_id):
        raise InvalidConfig
    entries = json.loads(output(*restic, "snapshots", "--json", snapshot_id))
    if len(entries) != 1:
        raise InvalidConfig
    snapshot = entries[0]
    if (
        snapshot["id"] != snapshot_id
        or snapshot["hostname"] != conf["hostname"]
        or not expected_tags.issubset(snapshot.get("tags", []))
        or len(snapshot["paths"]) != 1
    ):
        raise InvalidConfig
    path = Path(snapshot["paths"][0])
    if (
        not path.is_absolute()
        or ".." in path.parts
        or path.parts[-2:] != (VOLUME, "_data")
    ):
        raise InvalidConfig
    return path


def backup(restic, conf, uid, gid):
    path = volume_path()
    if (path.stat().st_uid, path.stat().st_gid) != (uid, gid):
        raise InvalidConfig
    ca = volume_identity(path, conf)
    expected = tags(conf, ca, uid, gid)
    messages = output(
        *restic,
        "--json",
        "backup",
        "--one-file-system",
        "--host",
        conf["hostname"],
        "--tag",
        ",".join(sorted(expected)),
        "--",
        str(path),
    ).splitlines()
    summary = json.loads(messages[-1])
    if summary["message_type"] != "summary":
        raise InvalidConfig
    selected = summary["snapshot_id"]
    # Restic's summary uses an abbreviated ID. Resolve it before recording a receipt.
    if not re.fullmatch(r"[0-9a-f]{8,64}", selected):
        raise InvalidConfig
    entries = json.loads(output(*restic, "snapshots", "--json", selected))
    if len(entries) != 1:
        raise InvalidConfig
    snapshot_id = entries[0]["id"]
    if verify_snapshot(restic, conf, snapshot_id, expected) != path:
        raise InvalidConfig
    return {"snapshot_id": snapshot_id, "ca_sha256": ca}


def restore(restic, conf, uid, gid, snapshot_id, ca):
    if not SNAPSHOT.fullmatch(ca):
        raise InvalidConfig
    expected = tags(conf, ca, uid, gid)
    snapshot_path = verify_snapshot(restic, conf, snapshot_id, expected)
    if command("podman", "volume", "exists", VOLUME).returncode != 1:
        raise InvalidConfig
    output("podman", "volume", "create", VOLUME)
    try:
        destination = volume_path()
        with tempfile.TemporaryDirectory(
            prefix="recovery-", dir=destination.parent
        ) as tmp:
            output(*restic, "restore", snapshot_id, "--target", tmp, "--verify")
            restored = Path(tmp).joinpath(*snapshot_path.parts[1:])
            if (
                restored != restored.resolve(strict=True)
                or volume_identity(restored, conf) != ca
                or (restored.stat().st_uid, restored.stat().st_gid) != (uid, gid)
            ):
                raise InvalidConfig
            require_stopped()
            # Both directories are on the volume filesystem. Replace only the empty one.
            restored.rename(destination)
    except BaseException:
        command("podman", "volume", "rm", VOLUME)
        raise
    return {"snapshot_id": snapshot_id, "ca_sha256": ca}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    for operation in ("backup", "restore"):
        target = sub.add_parser(operation)
        target.add_argument("--config", type=Path, required=True)
        target.add_argument("--repository-file", type=Path, required=True)
        target.add_argument("--password-file", type=Path, required=True)
        if operation == "restore":
            target.add_argument("--snapshot", required=True)
            target.add_argument("--ca-sha256", required=True)
            target.add_argument("--confirm-fenced-host", required=True, metavar="FQDN")
    args = parser.parse_args()
    try:
        if os.geteuid() != 0:
            raise InvalidConfig
        conf = settings(args.config)
        if args.operation == "restore" and args.confirm_fenced_host != conf["hostname"]:
            raise InvalidConfig
        fd = os.open(
            "/run/grethel-directory-recovery.lock",
            os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW,
            0o600,
        )
        with os.fdopen(fd, "r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            require_stopped()
            restic = restic_options(args.repository_file, args.password_file)
            uid, gid = mapping("/etc/subuid"), mapping("/etc/subgid")
            if args.operation == "backup":
                receipt = backup(restic, conf, uid, gid)
            else:
                receipt = restore(restic, conf, uid, gid, args.snapshot, args.ca_sha256)
    except InvalidConfig:
        print(json.dumps({"result": "refused"}))
        return 2
    except (
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        TypeError,
        IndexError,
        configparser.Error,
    ):
        print(json.dumps({"result": "failed"}))
        return 5
    print(json.dumps({"result": "ok", **receipt}, sort_keys=True))
    return 0
