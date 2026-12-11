import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from directory import container_recovery as recovery  # noqa: E402
from directory.cli import InvalidConfig  # noqa: E402

ID = "a" * 64
CA = "b" * 64


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.config = {"hostname": "ipa01.lab.test", "address": "10.20.30.10"}
        self.tags = recovery.tags(self.config, CA, 524288, 524288)

    def verify(self, path, tags=None):
        answer = [
            {
                "id": ID,
                "hostname": self.config["hostname"],
                "paths": [path],
                "tags": list(self.tags if tags is None else tags),
            }
        ]
        with patch.object(recovery, "output", return_value=json.dumps(answer)):
            return recovery.verify_snapshot(("restic",), self.config, ID, self.tags)

    def test_only_the_exact_volume_and_identity_are_accepted(self):
        path = "/var/lib/containers/storage/volumes/directory-ipa-data/_data"
        self.assertEqual(self.verify(path), Path(path))
        with self.assertRaises(InvalidConfig):
            self.verify(path, [recovery.BACKUP_TAG])
        with self.assertRaises(InvalidConfig):
            self.verify("/var/lib/../volumes/directory-ipa-data/_data")

    def test_restore_refuses_existing_data_before_running_a_restore(self):
        with (
            patch.object(recovery, "verify_snapshot"),
            patch.object(
                recovery, "command", return_value=subprocess.CompletedProcess([], 0)
            ),
            patch.object(recovery, "output") as output,
        ):
            with self.assertRaises(InvalidConfig):
                recovery.restore(("restic",), self.config, 524288, 524288, ID, CA)
            output.assert_not_called()
