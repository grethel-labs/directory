import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(importlib.util.find_spec('jsonschema') and importlib.util.find_spec('yaml'),
                     'requires the pinned controller environment')
class DirectoryContractTest(unittest.TestCase):
    def setUp(self):
        self.example = (ROOT / 'examples/config.yaml').read_text()

    def exercise(self, operation, config=None, target=None, confirm_restore=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'directory.yaml'
            path.write_text(self.example if config is None else config)
            command = [sys.executable, str(ROOT / 'bin/service'), operation,
                       '--config', str(path), '--format', 'json']
            if target:
                command += ['--target', target]
            if confirm_restore:
                command += ['--confirm-restore', confirm_restore]
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(result.stderr, '')
            return result.returncode, json.loads(result.stdout)

    def test_validate_and_plan_are_local_and_redacted(self):
        self.assertEqual(self.exercise('validate')[0], 0)
        first = self.exercise('plan')
        self.assertEqual(first, self.exercise('plan'))
        self.assertEqual(first[0], 0)
        self.assertEqual(first[1]['result'], 'planned')
        serialized = json.dumps(first[1])
        for internal in ('/run/credentials', 'workstation01', '10.20.30.10'):
            self.assertNotIn(internal, serialized)

    def test_schema_and_topology_reject_invalid_input(self):
        for config in (
            self.example + 'credential_value: synthetic-value\n',
            self.example + 'realm: IPA.LAB.TEST\n',
            self.example.replace('realm: IPA.LAB.TEST', 'realm: OTHER.LAB.TEST'),
            self.example.replace('ipa.lab.test', 'ipa.example.net').replace('IPA.LAB.TEST', 'IPA.EXAMPLE.NET'),
            self.example.replace('10.20.30.10', '8.8.8.8'),
            self.example.replace('30.20.10.in-addr.arpa.', '3.20.10.in-addr.arpa.'),
            self.example.replace('10.20.30.21', '10.20.30.10'),
            self.example.replace('login_members: [example-user]', 'login_members: [undeclared]'),
            self.example.replace('forwarders: [10.20.30.1]', 'forwarders: &default [10.20.30.1]'),
            self.example.replace('enabled: true', 'enabled: false'),
        ):
            with self.subTest(config=config):
                code, result = self.exercise('validate', config)
                self.assertEqual((code, result['result']), (2, 'invalid_config'))
                self.assertNotIn('synthetic-value', json.dumps(result))

    def test_operation_and_profile_status_are_distinct(self):
        target = 'workstation01.ipa.lab.test'
        code, result = self.exercise('enroll', self.example.replace('fedora-44', 'arch'), target)
        self.assertEqual((code, result['result']), (4, 'unsupported'))
        code, result = self.exercise('upgrade')
        self.assertEqual((code, result['result']), (3, 'not_implemented'))
        self.assertEqual(self.exercise('destroy')[0], 4)
        self.assertEqual(self.exercise('restore')[0], 4)
        self.assertEqual(self.exercise('enroll', target=target)[0], 2)

    def test_application_groups_require_unique_names_and_web_eligibility(self):
        import yaml

        config = yaml.safe_load(self.example)
        applications = [
            {'name': 'identity-netbird', 'members': ['example-user']},
            {'name': 'identity-wiki', 'members': []},
        ]
        config['policy']['web_application_groups'] = applications
        self.assertEqual(self.exercise('validate', yaml.safe_dump(config))[0], 0)
        for invalid in (
            [applications[0], {'name': 'identity-netbird', 'members': []}],
            [{'name': 'identity-admins', 'members': []}],
            [{'name': 'identity-wiki', 'members': ['undeclared']}],
        ):
            with self.subTest(groups=invalid):
                config['policy']['web_application_groups'] = invalid
                self.assertEqual(self.exercise('validate', yaml.safe_dump(config))[0], 2)


    def test_restore_requires_exact_disposable_target_confirmation(self):
        drill = self.example.replace('environment: example', 'environment: drill')
        drill += (
            'backup:\n'
            '  repository: sftp:backup:/snapshot\n'
            '  password_file: /run/credentials/directory/backup-password\n'
            '  snapshot: ' + 'a' * 64 + '\n'
        )
        for confirmation in (None, 'other.ipa.lab.test'):
            code, result = self.exercise('restore', drill, confirm_restore=confirmation)
            self.assertEqual((code, result['result']), (2, 'invalid_config'))

    def test_dns_update_policy_renders_exact_host_grants(self):
        import yaml
        from jinja2 import Environment

        policy_file = ROOT / 'ansible/roles/dns/tasks/main.yml'
        tasks = yaml.safe_load(policy_file.read_text())
        module = 'freeipa.ansible_freeipa.ipadnszone'
        render_task = next(
            task for task in tasks if 'directory_dns_update_policy' in task.get('ansible.builtin.set_fact', {})
        )
        policy_task = next(task for task in tasks if 'update_policy' in task.get(module, {}))
        jinja = Environment()
        inner = jinja.from_string(render_task['ansible.builtin.set_fact']['directory_dns_update_policy'])
        outer = jinja.from_string(policy_task[module]['update_policy'])
        directory = {'domain': 'ipa.lab.test', 'realm': 'IPA.LAB.TEST'}
        hosts = [{'fqdn': 'one.ipa.lab.test'}, {'fqdn': 'two.ipa.lab.test'}]
        rendered = outer.render(
            directory_dns_update_policy=inner.render(directory=directory, managed_clients=hosts)
        )
        self.assertEqual(
            rendered,
            r'grant host\047one.ipa.lab.test@IPA.LAB.TEST name one.ipa.lab.test. A; '
            r'grant host\047two.ipa.lab.test@IPA.LAB.TEST name two.ipa.lab.test. A;',
        )
        empty = outer.render(
            directory_dns_update_policy=inner.render(directory=directory, managed_clients=[])
        )
        self.assertEqual(empty, 'deny * wildcard *.ipa.lab.test. ANY;')
