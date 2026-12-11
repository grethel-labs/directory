"""Validate declarative directory settings and dispatch fixed playbooks."""
import argparse
import fcntl
import hashlib
import ipaddress
import json
import os
import ssl
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANSIBLE = ROOT / 'ansible'
PLAYBOOKS = ANSIBLE / 'playbooks'
SCHEMA = ROOT / 'schemas/directory.schema.json'
OPERATIONS = (
    'validate', 'plan', 'apply', 'status', 'health', 'backup', 'restore',
    'upgrade', 'destroy', 'enroll', 'unenroll',
)
LEGACY = {'service': 'directory', 'environment': 'example'}
PROFILES = {'rocky-9.9', 'ubuntu-24.04', 'fedora-44'}
PRIVATE = tuple(map(ipaddress.IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
RESERVED_USERS = {'admin', 'root', 'rocky', 'ops', 'breakglass'}


class InvalidConfig(ValueError):
    """A configuration rejected without exposing supplied values."""


def load(path):
    if path.stat().st_size > 256 * 1024:
        raise InvalidConfig
    source = path.read_text(encoding='utf-8')

    def unique_json(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise InvalidConfig
        return result

    try:
        values = json.loads(source, object_pairs_hook=unique_json)
    except json.JSONDecodeError:
        values = None
    if values == LEGACY:
        return values
    if values is None:
        import yaml

        class StrictLoader(yaml.SafeLoader):
            def construct_mapping(self, node, deep=False):
                mapping = super().construct_mapping(node, deep)
                if len(mapping) != len(node.value):
                    raise InvalidConfig
                return mapping

        try:
            if any(isinstance(token, (yaml.tokens.AliasToken, yaml.tokens.AnchorToken))
                   for token in yaml.scan(source)):
                raise InvalidConfig
            values = yaml.load(source, Loader=StrictLoader)
        except yaml.YAMLError as exc:
            raise InvalidConfig from exc

    from jsonschema import Draft202012Validator
    if not Draft202012Validator(json.loads(SCHEMA.read_text())).is_valid(values):
        raise InvalidConfig
    validate_topology(values)
    return values


def private_ip(value):
    address = ipaddress.IPv4Address(value)
    if not any(address in network for network in PRIVATE):
        raise InvalidConfig
    return address


def reverse_zone(subnet):
    octets = str(subnet.network_address).split('.')[:subnet.prefixlen // 8]
    return '.'.join(reversed(octets)) + '.in-addr.arpa.'


def managed_subnets(config):
    server = ipaddress.IPv4Network(config['server']['subnet'])
    routed = [ipaddress.IPv4Network(value) for value in config.get('client_reverse_subnets', [])]
    return [server, *sorted(routed)]


def ptr_record(host, subnets):
    address = ipaddress.IPv4Address(host['address'])
    subnet = next(subnet for subnet in subnets if address in subnet)
    if subnet.prefixlen % 8:
        return {'zone': address.reverse_pointer + '.', 'name': '@', 'value': host['fqdn'] + '.'}
    zone = reverse_zone(subnet)
    return {'zone': zone, 'name': address.reverse_pointer.removesuffix('.' + zone.rstrip('.')),
            'value': host['fqdn'] + '.'}


def validate_topology(config):
    server = config['server']
    domain = config['domain']
    if (config['realm'] != domain.upper() or len(domain.split('.')) < 3
            or not domain.endswith(('.test', '.internal', '.home.arpa'))
            or any(label.endswith('-') for label in domain.split('.'))):
        raise InvalidConfig
    subnets = managed_subnets(config)
    if (server['reverse_zone'] != reverse_zone(subnets[0])
            or any(not any(subnet.subnet_of(network) for network in PRIVATE) for subnet in subnets)
            or any(subnet.overlaps(other) for i, subnet in enumerate(subnets) for other in subnets[:i])):
        raise InvalidConfig
    fqdn_set, address_set, ssh_set = set(), set(), set()
    for host in [server, *config['clients']]:
        fqdn = host['fqdn']
        label, _, suffix = fqdn.partition('.')
        address = private_ip(host['address'])
        allowed_subnets = subnets[:1] if host is server else subnets
        ssh_address = ipaddress.IPv4Address(host.get('ssh_address', host['address']))
        if not ssh_address.is_loopback:
            private_ip(ssh_address)
        ssh_target = (ssh_address, host['ssh_port'])
        if (suffix != domain or label.endswith('-') or fqdn in fqdn_set
                or type(host['ssh_port']) is not int
                or address in address_set or ssh_target in ssh_set
                or not any(subnet.network_address < address < subnet.broadcast_address
                           for subnet in allowed_subnets)):
            raise InvalidConfig
        fqdn_set.add(fqdn)
        address_set.add(address)
        ssh_set.add(ssh_target)
    for value in server['forwarders']:
        if private_ip(value) == ipaddress.IPv4Address(server['address']):
            raise InvalidConfig
    for value in server['time_servers']:
        if value[0].isdigit():
            address = ipaddress.IPv4Address(value)
            if not (address.is_global or any(address in net for net in PRIVATE)):
                raise InvalidConfig
        if value in {server['address'], server['fqdn']} or value.endswith('.' + domain):
            raise InvalidConfig
    references = list(config['secrets'].values())
    references.extend(host['enrollment_keytab'] for host in config['clients'])
    if 'backup' in config:
        references.append(config['backup']['password_file'])
    if len(set(references)) != len(references):
        raise InvalidConfig

    policy = config['policy']
    users = {user['name']: user for user in policy['users']}
    services = policy.get('services', [])
    service_keys = {(item['type'], item['host']) for item in services}
    clients = {host['fqdn'] for host in config['clients'] if host['profile'] in PROFILES}
    if len(service_keys) != len(services) or any(host not in clients for _, host in service_keys):
        raise InvalidConfig
    protected = RESERVED_USERS | {host['ssh_user'] for host in [server, *config['clients']]}
    if len(users) != len(policy['users']) or protected.intersection(users):
        raise InvalidConfig
    for group in ('login_members', 'web_members', 'sudo_members'):
        if not set(policy[group]).issubset(users):
            raise InvalidConfig
    applications = policy.get('web_application_groups', [])
    if (len({app['name'] for app in applications}) != len(applications)
            or any(not set(app['members']).issubset(policy['web_members']) for app in applications)):
        raise InvalidConfig
    if (not any(users[name]['enabled'] for name in policy['login_members'])
            or not set(policy['sudo_members']).issubset(policy['login_members'])):
        raise InvalidConfig


def protected_file(value):
    path = Path(value)
    if path != path.resolve() or any(part in {'.', '..'} for part in value.split('/')):
        raise InvalidConfig
    info = path.lstat()
    parent = path.parent.stat()
    if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) not in {0o400, 0o600}
            or info.st_uid not in {0, os.geteuid()} or info.st_size == 0
            or parent.st_uid not in {0, os.geteuid()} or parent.st_mode & 0o022
            or not os.access(path, os.R_OK)):
        raise InvalidConfig


def inventory(config, client):
    def connection(host):
        return dict(ansible_host=host.get('ssh_address', host['address']),
                    ansible_port=host['ssh_port'], ansible_user=host['ssh_user'])

    server = config['server']
    groups = {'ipa_server': {'hosts': {server['fqdn']: connection(server)}}}
    subnets = managed_subnets(config)
    records = [ptr_record(host, subnets) for host in config['clients'] if host['profile'] in PROFILES]
    routed_zones = sorted({record['zone'] for record in records} - {server['reverse_zone']})
    if client:
        groups['ipa_client'] = {'hosts': {client['fqdn']: connection(client)}}
    known_hosts = config['ssh_known_hosts']
    identity = config['ssh_identity_public_key']
    return {'all': {'vars': {
        'ansible_ssh_common_args': (
            '-F /dev/null -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null '
            f'-o UserKnownHostsFile={known_hosts} -o BatchMode=yes '
            f'-o IdentityFile={identity} -o IdentitiesOnly=yes -o ForwardAgent=no'
        ),
        'directory': config, 'client': client,
        'client_reverse_record': ptr_record(client, subnets) if client else None,
        'directory_routed_reverse_zones': routed_zones,
        'directory_routed_ptr_records': [record for record in records if record['zone'] in routed_zones],
    }, 'children': groups}}


def run_playbook(operation, config, client):
    known_hosts = Path(config['ssh_known_hosts'])
    identity = Path(config['ssh_identity_public_key'])
    if not known_hosts.is_file() or not identity.is_file():
        raise InvalidConfig
    with identity.open('rb') as key:
        if not key.read(64).startswith((b'ssh-ed25519 ', b'ecdsa-sha2-', b'ssh-rsa ')):
            raise InvalidConfig
    required = {
        'apply': [*config['secrets'].values()],
        'unenroll': [config['secrets']['ipa_admin']],
    }.get(operation, [])
    for ref in required:
        protected_file(ref)

    lock_dir = ROOT / '.ansible'
    lock_dir.mkdir(mode=0o700, exist_ok=True)
    with (lock_dir / 'directory.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with tempfile.TemporaryDirectory(prefix='run-', dir=lock_dir) as tmp:
            manifest = Path(tmp) / 'inventory.json'
            receipt = Path(tmp) / 'backup-receipt.txt'
            rendered = inventory(config, client)
            if operation == 'backup':
                rendered['all']['vars']['directory_backup_receipt'] = str(receipt)
            manifest.write_text(json.dumps(rendered), encoding='utf-8')
            manifest.chmod(0o600)
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith('ANSIBLE_') and key not in {'TF_LOG', 'TF_LOG_PATH'}}
            env.update(
                ANSIBLE_CONFIG=str(ANSIBLE / 'ansible.cfg'),
                ANSIBLE_COLLECTIONS_PATH=str(lock_dir / 'collections'),
                ANSIBLE_COLLECTIONS_SCAN_SYS_PATH='False',
                ANSIBLE_LOCAL_TEMP=str(Path(tmp) / 'ansible'),
            )
            ansible = Path(sys.executable).with_name('ansible-playbook')
            if not ansible.is_file():
                return False, {}
            executed = subprocess.run(
                [str(ansible), '-i', str(manifest), str(PLAYBOOKS / f'{operation}.yml')],
                cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, check=False,
            )
            if executed.returncode != 0:
                return False, {}
            if operation == 'backup':
                if not receipt.is_file():
                    return False, {}
                snapshot = receipt.read_text(encoding='ascii').strip()
                if len(snapshot) != 64 or any(char not in '0123456789abcdef' for char in snapshot):
                    return False, {}
                return True, {'snapshot_id': snapshot}
            return True, {}


def execute(args):
    config = load(args.config)
    if config == LEGACY:
        if args.operation == 'validate':
            return 'valid', 0, {'scope': 'example scaffold configuration only'}
        if args.operation == 'status':
            return 'scaffold', 0, {'observed': False}
        return 'not_implemented', 3, {}
    operation = args.operation
    if operation != 'restore' and args.confirm_restore is not None:
        raise InvalidConfig
    client = None
    if operation in {'enroll', 'unenroll'}:
        client = next((host for host in config['clients'] if host['fqdn'] == args.target), None)
        if client is None:
            raise InvalidConfig
        if client['profile'] not in PROFILES:
            return 'unsupported', 4, {}
    elif args.target is not None:
        raise InvalidConfig
    if operation == 'validate':
        return 'valid', 0, {}
    if operation == 'plan':
        return 'planned', 0, {'server_profile': config['server']['profile'],
                             'client_profiles': sorted({c['profile'] for c in config['clients']}),
                             'unsupported_client_profiles': sorted({c['profile'] for c in config['clients']} - PROFILES),
                             'changes': ['install_or_reconcile_server', 'reconcile_directory_policy']}
    if operation == 'destroy':
        return 'unsupported', 4, {}
    if operation == 'upgrade':
        return 'not_implemented', 3, {}
    if operation in {'backup', 'restore'} and 'backup' not in config:
        return 'unsupported', 4, {}
    if operation == 'restore' and ('snapshot' not in config['backup'] or config['environment'] != 'drill'):
        return 'unsupported', 4, {}
    if operation == 'restore':
        if args.confirm_restore != config['server']['fqdn']:
            raise InvalidConfig
    if operation == 'enroll' and 'ca' not in config:
        raise InvalidConfig
    if operation == 'enroll':
        key_ref = Path(client['enrollment_keytab'])
        if key_ref.exists() or key_ref.is_symlink():
            protected_file(client['enrollment_keytab'])
        ca = config['ca']
        pem = Path(ca['certificate']).read_text(encoding='ascii').strip()
        if (pem.count('-----BEGIN CERTIFICATE-----') != 1
                or pem.count('-----END CERTIFICATE-----') != 1
                or hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest() != ca['sha256']):
            raise InvalidConfig
    success, details = run_playbook(operation, config, client)
    if not success:
        return 'failed', 5, {}
    if operation in {'status', 'health'}:
        details['observed'] = True
    return 'ok', 0, details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=OPERATIONS)
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--format', choices=('human', 'json'), default='human')
    parser.add_argument('--target', help='configured client FQDN for enrollment or retirement')
    parser.add_argument('--confirm-restore', metavar='FQDN',
                        help='repeat the isolated restore target FQDN')
    args = parser.parse_args()
    try:
        result, code, details = execute(args)
    except (ValueError, UnicodeError, RecursionError):
        result, code, details = 'invalid_config', 2, {}
    except FileNotFoundError:
        result, code, details = 'invalid_config', 2, {}
    except ImportError:
        result, code, details = 'dependency_unavailable', 5, {}
    except OSError:
        result, code, details = 'failed', 5, {}
    payload = dict(operation=args.operation, service='directory', result=result, **details)
    print(json.dumps(payload, sort_keys=True) if args.format == 'json' else f'{args.operation}: {result}')
    return code


if __name__ == '__main__':
    sys.exit(main())
