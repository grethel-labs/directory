import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_routed_workstation_requires_explicit_private_reverse_scope(self):
        import yaml

        config = yaml.safe_load(self.example)
        config['clients'][0]['address'] = '10.20.70.14'
        config['client_reverse_subnets'] = ['10.20.70.12/30']
        self.assertEqual(self.exercise('validate', yaml.safe_dump(config))[0], 0)
        for invalid in (
            [], ['10.20.0.0/16'], ['10.20.70.12/30', '10.20.70.0/24'],
            ['10.20.70.13/30'], ['10.20.70.12/31'], ['203.0.113.12/30'],
        ):
            with self.subTest(subnets=invalid):
                config['client_reverse_subnets'] = invalid
                self.assertEqual(self.exercise('validate', yaml.safe_dump(config))[0], 2)
        config['client_reverse_subnets'] = ['10.20.70.12/30']
        for address in ('10.20.70.11', '10.20.70.12', '10.20.70.15'):
            with self.subTest(address=address):
                config['clients'][0]['address'] = address
                self.assertEqual(self.exercise('validate', yaml.safe_dump(config))[0], 2)

    def test_routed_apply_and_retirement_use_the_same_exact_ptr(self):
        import yaml

        with patch.object(sys, 'path', [str(ROOT / 'src'), *sys.path]):
            from directory.cli import inventory

        config = yaml.safe_load(self.example)
        host = config['clients'][0]
        self.assertEqual(inventory(config, host)['all']['vars']['client_reverse_record'], {
            'zone': '30.20.10.in-addr.arpa.', 'name': '21', 'value': 'workstation01.ipa.lab.test.',
        })
        host['address'] = '10.20.70.14'
        for subnet, zone, name in (
            ('10.20.70.12/30', '14.70.20.10.in-addr.arpa.', '@'),
            ('10.20.70.0/24', '70.20.10.in-addr.arpa.', '14'),
        ):
            with self.subTest(subnet=subnet):
                config['client_reverse_subnets'] = [subnet]
                retirement = inventory(config, host)['all']['vars']['client_reverse_record']
                apply = inventory(config, None)['all']['vars']
                self.assertEqual(retirement, {'zone': zone, 'name': name, 'value': host['fqdn'] + '.'})
                self.assertEqual(apply['directory_routed_reverse_zones'], [zone])
                self.assertEqual(apply['directory_routed_ptr_records'], [retirement])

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

    def test_identity_mail_is_optional_and_validated(self):
        import yaml

        config = yaml.safe_load(self.example)
        user = config['policy']['users'][0]
        self.assertEqual(self.exercise('validate', yaml.safe_dump(config))[0], 0)
        del user['mail']
        self.assertEqual(self.exercise('validate', yaml.safe_dump(config))[0], 0)
        user['mail'] = 'example-user@'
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
