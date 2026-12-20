"""A fake FreeIPA JSON-RPC server for the tests, as an httpx transport.

It answers like FreeIPA 4.12 (`ipaserver/rpcserver.py`, `ipaserver/plugins/*.py` of
release-4-12-0): `/ipa/session/login_password` sets the `ipa_session` cookie,
`/ipa/session/json` answers 401 without a valid session, both refuse a request
without a Referer below `https://<host>/ipa`, errors carry `code`, `name` and
`message`, DNS names are `{"__dns_name__": ...}`.
"""

from __future__ import annotations

import base64
import datetime
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

HOST = "ipa.example.org"
URL = f"https://{HOST}/ipa"
BASE_DN = "dc=ipa,dc=example,dc=org"
REALM = "IPA.EXAMPLE.ORG"
PANEL_USER = "opstend-directory-panel"
PANEL_DN = f"uid={PANEL_USER},cn=users,cn=accounts,{BASE_DN}"
PASSWORD = "panel-password-0123456789"
CA_NOT_AFTER = datetime.datetime(2046, 5, 1, 12, 0, tzinfo=datetime.UTC)


def dns(name: str) -> dict[str, str]:
    return {"__dns_name__": name}


def ca_der() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Certificate Authority")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime(2026, 5, 1, tzinfo=datetime.UTC))
        .not_valid_after(CA_NOT_AFTER)
        .sign(key, hashes.SHA256())
    )
    return base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode()


class Refused(Exception):  # noqa: N818 - a FreeIPA error in the making
    def __init__(self, code: int, name: str, message: str) -> None:
        super().__init__(message)
        self.code, self.name, self.message = code, name, message


def not_found(key: str, kind: str) -> Refused:
    return Refused(4001, "NotFound", f"{key}: {kind} not found")


@dataclass
class FakeIPA:
    users: dict[str, dict[str, Any]] = field(default_factory=dict)
    groups: dict[str, dict[str, Any]] = field(default_factory=dict)
    # FreeIPA roles with their direct members (`member_user`, `member_group`).
    roles: dict[str, dict[str, Any]] = field(default_factory=dict)
    hosts: dict[str, dict[str, Any]] = field(default_factory=dict)
    zones: dict[str, dict[str, dict[str, list[str]]]] = field(default_factory=dict)
    password: str = PASSWORD
    password_expired: bool = False
    # Methods FreeIPA refuses, with (code, name, message).
    refuse: dict[str, tuple[int, str, str]] = field(default_factory=dict)
    # 401 on the next this many JSON calls, as after a session expired on the server.
    expire: int = 0
    # The LDAP server's size limit for searches without an own one.
    server_limit: int = 100000
    logins: int = 0
    calls: list[tuple[str, list[Any], dict[str, Any]]] = field(default_factory=list)
    sessions: set[str] = field(default_factory=set)
    random_passwords: list[str] = field(default_factory=list)
    ca: str = field(default_factory=ca_der)
    # Methods that answer as if they worked but change nothing (a replica that lags,
    # a plugin that drops the change): the panel must notice by reading back.
    ignore: set[str] = field(default_factory=set)

    @classmethod
    def sample(cls) -> FakeIPA:
        ipa = cls()
        ipa.groups["admins"] = {"description": "Account administrators group"}
        ipa.groups["staff"] = {"description": "People of the house", "member_group": ["admins"]}
        ipa.groups["ipausers"] = {"description": "Default group for all users"}
        ipa.add_user("admin", "Administrator", "", groups=["admins"])
        ipa.add_user(PANEL_USER, "OpsTend", "directory-panel")
        ipa.add_user("alice", "Alice", "Example", mail="alice@example.org", groups=["staff"])
        ipa.add_user("bob", "Bob", "Example", locked=True)
        ipa.hosts["ipa.example.org"] = {"has_keytab": True, "has_password": False,
                                        "nsosversion": ["10.1"]}  # fmt: skip
        ipa.hosts["client.example.org"] = {"has_keytab": False, "has_password": True}
        ipa.zones["example.org."] = {
            "@": {"nsrecord": ["ipa.example.org."]},
            "ipa": {"arecord": ["192.0.2.10"]},
            "app": {"arecord": ["192.0.2.20"], "txtrecord": ["made-by=opstend"]},
            "_kerberos": {"txtrecord": [REALM]},
        }
        ipa.zones["2.0.192.in-addr.arpa."] = {"10": {"ptrrecord": ["ipa.example.org."]}}
        return ipa

    def add_user(
        self,
        uid: str,
        first: str,
        last: str,
        *,
        mail: str | None = None,
        groups: list[str] | None = None,
        locked: bool = False,
    ) -> None:
        self.users[uid] = {
            "givenname": first,
            "sn": last,
            "cn": f"{first} {last}".strip(),
            "mail": mail,
            "nsaccountlock": locked,
        }
        for group in groups or []:
            self.groups.setdefault(group, {}).setdefault("member_user", []).append(uid)

    # The transport ----------------------------------------------------------------

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.url.host != HOST or not request.headers.get("referer", "").startswith(URL):
            return httpx.Response(400, text="denied")
        if request.url.path == "/ipa/session/login_password":
            return self._login(request)
        if request.url.path == "/ipa/session/json":
            return self._json(request)
        return httpx.Response(404)

    def _login(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["content-type"] == "application/x-www-form-urlencoded"
        form = parse_qs(request.content.decode())
        self.logins += 1
        if form.get("user") != [PANEL_USER] or form.get("password") != [self.password]:
            return httpx.Response(
                401, headers={"X-IPA-Rejection-Reason": "invalid-password"}, text="<html/>"
            )
        if self.password_expired:
            return httpx.Response(
                401, headers={"X-IPA-Rejection-Reason": "password-expired"}, text="<html/>"
            )
        token = secrets.token_hex(8)
        self.sessions.add(token)
        cookie = f"ipa_session=MagBearerToken={token};path=/ipa;httponly;secure;"
        return httpx.Response(200, headers={"Set-Cookie": cookie})

    def _json(self, request: httpx.Request) -> httpx.Response:
        cookie = request.headers.get("cookie", "")
        token = cookie.partition("ipa_session=MagBearerToken=")[2].split(";")[0]
        if token not in self.sessions:
            return httpx.Response(401)
        if self.expire:
            self.expire -= 1
            self.sessions.clear()
            return httpx.Response(401)
        body = json.loads(request.content)
        args, options = body["params"]
        assert options.pop("version") == "2.254"
        try:
            result = self.run(body["method"], args, options)
            error = None
        except Refused as exc:
            result, error = None, {"code": exc.code, "name": exc.name, "message": exc.message,
                                   "data": {}}  # fmt: skip
        answer = {"result": result, "error": error, "id": body.get("id"),
                  "principal": f"{PANEL_USER}@{REALM}", "version": "4.12.2"}  # fmt: skip
        return httpx.Response(200, json=answer)

    # The commands -----------------------------------------------------------------

    def run(self, method: str, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((method, args, options))
        if method in self.refuse:
            raise Refused(*self.refuse[method])
        if method in self.ignore:
            return {"result": True, "value": args[0] if args else "", "completed": 1,
                    "failed": {"member": {"user": [], "group": []}}}  # fmt: skip
        handler: Callable[[list[Any], dict[str, Any]], dict[str, Any]] = getattr(
            self, f"cmd_{method}"
        )
        return handler(args, options)

    def _found(self, rows: list[dict[str, Any]], options: dict[str, Any]) -> dict[str, Any]:
        limit = options.get("sizelimit")
        limit = self.server_limit if not limit else min(limit, self.server_limit)
        truncated = len(rows) > limit
        rows = rows[:limit]
        return {"result": rows, "count": len(rows), "truncated": truncated, "summary": None}

    def cmd_ping(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        return {"summary": "IPA server version 4.12.2. API version 2.254"}

    def cmd_env(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        values = {"realm": REALM, "basedn": BASE_DN, "host": HOST}
        wanted = args or list(values)
        return {"result": {k: values[k] for k in wanted}, "count": len(wanted),
                "total": len(values), "summary": None}  # fmt: skip

    def cmd_ca_show(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        if args != ["ipa"]:
            raise not_found(args[0], "Certificate Authority")
        return {"result": {"cn": ["ipa"], "certificate": self.ca}, "value": "ipa",
                "summary": None}  # fmt: skip

    def cmd_topologysuffix_verify(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        return {"result": {"in_order": True, "connect_errors": [], "max_agmts_errors": [],
                           "max_agmts": 4}}  # fmt: skip

    def _user_entry(self, uid: str, options: dict[str, Any]) -> dict[str, Any]:
        user = self.users[uid]
        entry: dict[str, Any] = {"uid": [uid], "givenname": [user["givenname"]],
                                 "sn": [user["sn"]], "cn": [user["cn"]],
                                 "nsaccountlock": user["nsaccountlock"],
                                 "dn": f"uid={uid},cn=users,cn=accounts,{BASE_DN}"}  # fmt: skip
        if user["mail"]:
            entry["mail"] = [user["mail"]]
        if user.get("userclass"):
            entry["userclass"] = list(user["userclass"])
        if not options.get("no_members", True):
            entry.update(self._memberof("member_user", uid))
        return entry

    def _parents(self, key: str, name: str) -> tuple[set[str], set[str]]:
        """The groups an entry is a direct member of, and those it is in through them."""
        direct = {g for g, d in self.groups.items() if name in d.get(key, [])}
        seen: set[str] = set()
        todo = list(direct)
        while todo:
            group = todo.pop()
            for parent, d in self.groups.items():
                if group in d.get("member_group", []) and parent not in seen:
                    seen.add(parent)
                    todo.append(parent)
        return direct, seen - direct

    def _memberof(self, key: str, name: str) -> dict[str, list[str]]:
        """`memberof_*` and `memberofindirect_*` as FreeIPA shows them (only when not empty)."""
        direct, indirect = self._parents(key, name)
        roles = {r for r, d in self.roles.items() if name in d.get(key, [])}
        groups = direct | indirect
        through = {r for r, d in self.roles.items() if groups & set(d.get("member_group", []))}
        through -= roles
        found = {"memberof_group": direct, "memberofindirect_group": indirect,
                 "memberof_role": roles, "memberofindirect_role": through}  # fmt: skip
        return {k: sorted(v) for k, v in found.items() if v}

    def cmd_user_show(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        [uid] = args
        if uid not in self.users:
            raise not_found(uid, "user")
        return {"result": self._user_entry(uid, options), "value": uid}

    def cmd_user_find(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        uids = sorted(self.users)
        if options.get("pkey_only"):
            return self._found([{"uid": [u]} for u in uids], options)
        found = [self._user_entry(u, options) for u in uids]
        if not options.get("all"):
            # Like FreeIPA: a search lists memberships only with all.
            found = [{k: v for k, v in e.items() if not k.startswith("memberof")} for e in found]
        return self._found(found, options)

    def cmd_user_add(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        [uid] = args
        if uid in self.users:
            raise Refused(4002, "DuplicateEntry", f'user with name "{uid}" already exists')
        mail = (options.get("mail") or [None])[0]
        self.add_user(uid, options["givenname"], options["sn"], mail=mail, groups=["ipausers"])
        if options.get("userclass"):
            self.users[uid]["userclass"] = list(options["userclass"])
        entry = self._user_entry(uid, {"no_members": False})
        if options.get("random"):
            password = secrets.token_urlsafe(12)
            self.random_passwords.append(password)
            entry["randompassword"] = password
        return {"result": entry, "value": uid, "summary": f'Added user "{uid}"'}

    def cmd_user_mod(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        [uid] = args
        if uid not in self.users:
            raise not_found(uid, "user")
        if "userclass" in options:
            self.users[uid]["userclass"] = list(options["userclass"])
        entry = self._user_entry(uid, {"no_members": False})
        if options.get("random"):
            password = secrets.token_urlsafe(12)
            self.random_passwords.append(password)
            entry["randompassword"] = password
        return {"result": entry, "value": uid, "summary": f'Modified user "{uid}"'}

    def _lock(self, args: list[Any], locked: bool) -> dict[str, Any]:
        [uid] = args
        if uid not in self.users:
            raise not_found(uid, "user")
        if self.users[uid]["nsaccountlock"] == locked:
            if locked:
                raise Refused(4010, "AlreadyInactive", "This entry is already disabled")
            raise Refused(4009, "AlreadyActive", "This entry is already enabled")
        self.users[uid]["nsaccountlock"] = locked
        word = "Disabled" if locked else "Enabled"
        return {"result": True, "value": uid, "summary": f'{word} user account "{uid}"'}

    def cmd_user_disable(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        return self._lock(args, True)

    def cmd_user_enable(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        return self._lock(args, False)

    def _group_entry(self, cn: str, options: dict[str, Any]) -> dict[str, Any]:
        group = self.groups[cn]
        entry: dict[str, Any] = {"cn": [cn]}
        if group.get("description"):
            entry["description"] = [group["description"]]
        if not options.get("no_members", True):
            for key in ("member_user", "member_group"):
                if group.get(key):
                    entry[key] = sorted(group[key])
            nested = [self.groups[g] for g in group.get("member_group", [])]
            indirect = sorted(u for g in nested for u in g.get("member_user", []))
            if indirect:
                entry["memberindirect_user"] = indirect
            entry.update(self._memberof("member_group", cn))
        return entry

    def cmd_group_find(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        names = sorted(self.groups)
        if options.get("pkey_only"):
            return self._found([{"cn": [n]} for n in names], options)
        return self._found([self._group_entry(n, options) for n in names], options)

    def cmd_group_show(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        [cn] = args
        if cn not in self.groups:
            raise not_found(cn, "group")
        return {"result": self._group_entry(cn, options), "value": cn, "summary": None}

    def cmd_group_add(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        [cn] = args
        if cn in self.groups:
            raise Refused(4002, "DuplicateEntry", f'group with name "{cn}" already exists')
        self.groups[cn] = {"description": options.get("description")}
        return {"result": self._group_entry(cn, {}), "value": cn, "summary": f'Added group "{cn}"'}

    def _members(self, args: list[Any], options: dict[str, Any], add: bool) -> dict[str, Any]:
        [cn] = args
        if cn not in self.groups:
            raise not_found(cn, "group")
        members = self.groups[cn].setdefault("member_user", [])
        failed: list[list[str]] = []
        done = 0
        for uid in options.get("user", []):
            if uid not in self.users:
                failed.append([uid, "no such entry"])
            elif add and uid in members:
                failed.append([uid, "This entry is already a member"])
            elif not add and uid not in members:
                failed.append([uid, "This entry is not a member"])
            else:
                if add:
                    members.append(uid)
                else:
                    members.remove(uid)
                done += 1
        return {"result": self._group_entry(cn, {"no_members": False}), "completed": done,
                "failed": {"member": {"user": failed, "group": []}}}  # fmt: skip

    def cmd_group_add_member(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        return self._members(args, options, True)

    def cmd_group_remove_member(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        return self._members(args, options, False)

    def cmd_dnszone_find(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        return self._found([{"idnsname": [dns(z)]} for z in sorted(self.zones)], options)

    def cmd_dnsrecord_find(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        zone = args[0]
        if zone not in self.zones:
            raise not_found(zone.rstrip("."), "DNS zone")
        rows: list[dict[str, Any]] = []
        for name, records in sorted(self.zones[zone].items()):
            if options.get("pkey_only"):
                rows.append({"idnsname": [dns(name)]})
            else:
                rows.append({"idnsname": [dns(name)], **records})
        return self._found(rows, options)

    def cmd_host_find(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        names = sorted(self.hosts)
        if options.get("pkey_only"):
            return self._found([{"fqdn": [n]} for n in names], options)
        # Like FreeIPA: host_find does not say whether a host has a keytab, host_show does.
        rows = [
            {"fqdn": [n], **{k: v for k, v in self.hosts[n].items() if not k.startswith("has_")}}
            for n in names
        ]
        return self._found(rows, options)

    def cmd_host_show(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        [fqdn] = args
        if fqdn not in self.hosts:
            raise not_found(fqdn, "host")
        return {"result": {"fqdn": [fqdn], **self.hosts[fqdn]}, "value": fqdn, "summary": None}

    def cmd_host_add(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        [fqdn] = args
        if fqdn in self.hosts:
            raise Refused(4002, "DuplicateEntry", f'host with name "{fqdn}" already exists')
        if not options.get("force") and fqdn.split(".", 1)[1] + "." not in self.zones:
            raise Refused(
                4001,
                "DNSNotARecordError",
                f"Host '{fqdn}' does not have corresponding DNS A/AAAA record",
            )
        self.hosts[fqdn] = {"has_keytab": False, "has_password": bool(options.get("random"))}
        entry: dict[str, Any] = {"fqdn": [fqdn], **self.hosts[fqdn]}
        if options.get("random"):
            password = secrets.token_urlsafe(12)
            self.random_passwords.append(password)
            entry["randompassword"] = password
        return {"result": entry, "value": fqdn, "summary": f'Added host "{fqdn}"'}

    def cmd_host_del(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        [fqdn] = args
        if fqdn not in self.hosts:
            raise not_found(fqdn, "host")
        del self.hosts[fqdn]
        return {"result": {"failed": []}, "value": [fqdn], "summary": f'Deleted host "{fqdn}"'}

    def cmd_batch(self, args: list[Any], options: dict[str, Any]) -> dict[str, Any]:
        results = []
        for call in args:
            sub_args, sub_options = call["params"]
            try:
                result = self.run(call["method"], sub_args, dict(sub_options))
                result["error"] = None
                keep = options.get("keeponly")
                if keep and isinstance(result.get("result"), dict):
                    result["result"] = {k: v for k, v in result["result"].items() if k in keep}
            except Refused as exc:
                result = {"error": exc.message, "error_code": exc.code, "error_name": exc.name,
                          "error_kw": {}}  # fmt: skip
            results.append(result)
        return {"count": len(results), "results": results}
