import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples/container.toml"


class ContainerTest(unittest.TestCase):
    def render(self, path, *flags):
        return subprocess.run(
            [str(ROOT / "bin/container"), "render", "--config", str(path), *flags],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_quadlet_is_pinned_and_does_not_publish_host_ports(self):
        boot = self.render(EXAMPLE, "--bootstrap")
        steady = self.render(EXAMPLE)
        bridge = self.render(EXAMPLE, "--network")
        self.assertEqual(
            (boot.returncode, steady.returncode, bridge.returncode), (0, 0, 0)
        )
        for output in (boot.stdout, steady.stdout):
            self.assertRegex(output, r"@sha256:[a-f0-9]{64}\n")
            self.assertIn("Volume=directory-ipa-data:/data:Z", output)
            self.assertIn("ReadOnly=true", output)
            self.assertIn("--userns=auto:size=65536", output)
            self.assertIn("IP=10.20.30.10", output)
            self.assertNotIn("PublishPort", output)
            self.assertNotIn("--privileged", output)
            self.assertIn("--hosts-file=none", output)
        self.assertIn("Secret=directory-ipa-bootstrap", boot.stdout)
        self.assertIn("DNS=10.20.20.53", boot.stdout)
        self.assertIn("Restart=no", boot.stdout)
        self.assertNotIn("Secret=", steady.stdout)
        self.assertIn("DNS=127.0.0.1", steady.stdout)
        self.assertIn("Gateway=10.20.30.1", bridge.stdout)
        # Podman 5.4's Quadlet rejects the InterfaceName= key.
        self.assertIn("PodmanArgs=--interface-name=gl-directory", bridge.stdout)
        self.assertNotIn("InterfaceName=", bridge.stdout)

    def test_profile_pins_the_mirrored_digests(self):
        manifest = json.loads((ROOT / "config/freeipa-image.json").read_text())
        sys.path.insert(0, str(ROOT / "src"))
        from directory import container

        self.assertEqual(container.IMAGE, manifest["mirror"])
        self.assertEqual(
            {arch: f"sha256:{digest}" for arch, digest in container.IMAGES.items()},
            manifest["platforms"],
        )

    def test_a_forwarder_on_the_host_answers_dns_only(self):
        rules = self.render(EXAMPLE, "--firewall")
        self.assertEqual(rules.returncode, 0)
        chain = rules.stdout.split("chain input {")[1].split("chain forward {")[0]
        lines = [line.strip() for line in chain.splitlines()]
        match = 'iifname "gl-directory" ip saddr 10.20.30.10 ip daddr { 10.20.20.53 }'
        self.assertEqual(
            lines[3:6],
            [
                f"{match} udp dport 53 accept",
                f"{match} tcp dport 53 accept",
                'iifname "gl-directory" drop',
            ],
        )

    def test_rejects_non_private_ip_gateway_and_unsafe_hostname(self):
        template = EXAMPLE.read_text()
        with tempfile.TemporaryDirectory() as work:
            conf = Path(work) / "directory.toml"
            for old, new in (
                ("10.20.30.10", "203.0.113.10"),
                ("10.20.30.10", "10.20.30.1"),
                ("ipa01.ipa.lab.test", "ipa01%t.ipa.lab.test"),
                ("10.20.20.53", "10.20.30.11"),
            ):
                with self.subTest(value=new):
                    conf.write_text(template.replace(old, new))
                    result = self.render(conf)
                    self.assertEqual(result.returncode, 2)
                    self.assertNotIn(new, result.stderr)

    def test_bootstrap_values_enter_only_through_podman_stdin(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            command = root / "podman"
            command.write_text(
                "#!/bin/sh\n"
                'test "$*" = "secret create directory-ipa-bootstrap -" || exit 1\n'
                'grep -q -x -e "--admin-password=temporary-test-admin-password"\n'
            )
            command.chmod(0o700)
            admin = root / "admin"
            admin.write_text("temporary-test-admin-password\n")
            admin.chmod(0o600)
            manager = root / "manager"
            manager.write_text("temporary-test-manager-password\n")
            manager.chmod(0o600)
            with patch.dict(os.environ, {"PATH": f"{root}:{os.environ['PATH']}"}):
                result = subprocess.run(
                    [
                        str(ROOT / "bin/container"),
                        "bootstrap-secret",
                        "--config",
                        str(EXAMPLE),
                        "--admin-file",
                        str(admin),
                        "--manager-file",
                        str(manager),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            self.assertEqual(result.returncode, 0)
            self.assertNotIn("temporary-test-", result.stdout + result.stderr)

    def test_bootstrap_refuses_passwords_the_ca_setup_cannot_import(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            for name, value in (("admin", "a" * 49), ("manager", "b" * 48)):
                (root / name).write_text(value + "\n")
                (root / name).chmod(0o600)
            result = subprocess.run(
                [
                    str(ROOT / "bin/container"),
                    "bootstrap-secret",
                    "--config",
                    str(EXAMPLE),
                    "--admin-file",
                    str(root / "admin"),
                    "--manager-file",
                    str(root / "manager"),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2)
