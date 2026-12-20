"""The panel's actions: each one reads or changes the Directory through JSON-RPC."""

from __future__ import annotations

import base64
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from cryptography import x509

from directory_panel.ipa import Client, IpaError


class Refusal(Exception):  # noqa: N818 - a refusal for a person, not a fault
    """The panel refuses the request; the message says why."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Context:
    own_user: str  # the FreeIPA user this panel signs in as
    directory_host: str = ""  # the Directory server, which the panel never removes


@dataclass(frozen=True)
class Action:
    id: str
    read: bool
    run: Callable[[Client, dict[str, Any], Context], Any]
    # Changing actions: the one sentence for the job's preview (OPSTEND_PREVIEW=1). It
    # checks the input like `run` would, without asking the Directory.
    effect: Callable[[dict[str, Any], Context], str] | None = None
    input: dict[str, Any] | None = None
    role: str | None = None  # operator | admin, for changing actions
    secret: tuple[str, ...] = ()


ACTIONS: dict[str, Action] = {}


# What every action may use -----------------------------------------------------------

ROWS = 2000  # rows of a table at most; more is said in `status` (`*_truncated`)
LIST = 20  # names in one cell at most; the rest is counted
BATCH = 200  # commands in one `batch` request
# Never locked through the panel: FreeIPA's administrator and OpsTend's own account,
# without which OpsTend can no longer manage the Directory (or this panel's account).
PROTECTED = frozenset({"admin", "opstend"})
# A name whose TXT records hold this was made by OpsTend (see integration/opstend/README.md).
MARK = "made-by=opstend"

USER = {"type": "string", "title": "User name", "pattern": "^[a-z_][a-z0-9_.-]{0,31}$"}
# A new group gets a name without spaces; an existing one may have them (FreeIPA's own
# "trust admins"), and names only travel inside JSON-RPC.
GROUP = {"type": "string", "title": "Group", "pattern": "^[a-z0-9_.][a-z0-9_.-]{0,62}$"}
EXISTING_GROUP = {
    "type": "string",
    "title": "Group",
    "pattern": "^[a-z0-9_.][a-z0-9_. -]{0,62}$",
}


def schema(required: list[str], **fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": required,
        "properties": fields,
    }


def first(entry: dict[str, Any], key: str) -> str:
    value = entry.get(key)
    if isinstance(value, list):
        value = value[0] if value else None
    return "" if value is None else str(value)


def many(entry: dict[str, Any], key: str) -> list[str]:
    value = entry.get(key) or []
    return sorted(str(v) for v in (value if isinstance(value, list) else [value]))


def flag(entry: dict[str, Any], key: str) -> bool:
    value = entry.get(key)
    if isinstance(value, list):
        value = value[0] if value else False
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return bool(value)


def capped(names: list[str]) -> list[str]:
    """At most LIST names; the rest as one more entry saying how many."""
    if len(names) <= LIST:
        return names
    return [*names[:LIST], f"… {len(names) - LIST} more"]


def rows(answer: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in answer.get("result") or [] if isinstance(r, dict)]


def register(action: Action) -> Action:
    ACTIONS[action.id] = action
    return action


# Reading -----------------------------------------------------------------------------


def _count(client: Client, method: str, args: list[Any] | None = None) -> tuple[int, bool]:
    answer = client.call(method, args or [], {"pkey_only": True, "sizelimit": 0})
    return int(answer.get("count") or 0), bool(answer.get("truncated"))


def _zones(client: Client) -> list[str]:
    answer = client.call("dnszone_find", [], {"pkey_only": True, "sizelimit": 0})
    return [first(z, "idnsname") for z in rows(answer) if first(z, "idnsname")]


def _ca_expires(client: Client) -> str | None:
    der = first(client.call("ca_show", ["ipa"])["result"], "certificate")
    cert = x509.load_der_x509_certificate(base64.b64decode(der))
    return cert.not_valid_after_utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def _replication_ok(client: Client) -> bool:
    """FreeIPA's own check of the replication topology of each suffix it has."""
    ok = True
    for suffix in ("domain", "ca"):
        try:
            answer = client.call("topologysuffix_verify", [suffix])
        except IpaError as exc:
            if suffix == "ca" and exc.name == "NotFound":
                continue  # a Directory without a CA replicates no CA suffix
            raise
        ok = ok and bool((answer.get("result") or {}).get("in_order"))
    return ok


def status(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    """The facts of the Directory; each one None when FreeIPA does not say it to the panel."""
    out: dict[str, Any] = {
        "realm": None,
        "server": client.host,
        "address": f"{client.base}/ui/",
        "version": None,
        "account": ctx.own_user,
    }

    def fact(name: str, read: Callable[[], Any]) -> None:
        try:
            out[name] = read()
        except IpaError:
            out[name] = None

    def version() -> str | None:
        found = re.search(r"IPA server version ([^ ]+?)\. ", client.call("ping").get("summary", ""))
        return found.group(1) if found else None

    fact("version", version)
    fact("realm", lambda: client.call("env", ["realm"])["result"].get("realm"))
    for name, method in (("people", "user_find"), ("groups", "group_find"), ("hosts", "host_find")):
        try:
            count, truncated = _count(client, method)
            out[name], out[f"{name}_truncated"] = count, truncated or count > ROWS
        except IpaError:
            out[name], out[f"{name}_truncated"] = None, None
    try:
        counted = [_count(client, "dnsrecord_find", [zone]) for zone in _zones(client)]
        total = sum(c for c, _ in counted)
        out["dns_records"] = total
        out["dns_truncated"] = any(t for _, t in counted) or total > ROWS
    except IpaError:
        out["dns_records"], out["dns_truncated"] = None, None
    fact("ca_expires", lambda: _ca_expires(client))
    fact("replication_ok", lambda: _replication_ok(client))
    return out


def people(client: Client, data: dict[str, Any], ctx: Context) -> list[dict[str, Any]]:
    # A search lists memberships only with all.
    answer = client.call("user_find", [], {"all": True, "no_members": False, "sizelimit": ROWS})
    return [
        {
            "uid": first(user, "uid"),
            "name": " ".join(n for n in (first(user, "givenname"), first(user, "sn")) if n),
            "email": first(user, "mail"),
            "locked": flag(user, "nsaccountlock"),
            "groups": capped(many(user, "memberof_group")),
        }
        for user in rows(answer)[:ROWS]
    ]


def groups(client: Client, data: dict[str, Any], ctx: Context) -> list[dict[str, Any]]:
    answer = client.call("group_find", [], {"no_members": False, "sizelimit": ROWS})
    out = []
    for group in rows(answer)[:ROWS]:
        users, subgroups = many(group, "member_user"), many(group, "member_group")
        out.append(
            {
                "name": first(group, "cn"),
                "description": first(group, "description"),
                "members": len(users) + len(subgroups),
                "users": capped(users),
                "subgroups": capped(subgroups),
            }
        )
    return out


def group_members(client: Client, data: dict[str, Any], ctx: Context) -> list[dict[str, Any]]:
    group = client.call("group_show", [data["group"]], {"no_members": False})["result"]
    out = []
    for key, kind, direct in (
        ("member_user", "user", True),
        ("member_group", "group", True),
        ("memberindirect_user", "user", False),
        ("memberindirect_group", "group", False),
    ):
        out += [{"name": n, "kind": kind, "direct": direct} for n in many(group, key)]
    return out[:ROWS]


RECORD = re.compile(r"^([a-z0-9]+)record$")


def dns_records(client: Client, data: dict[str, Any], ctx: Context) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for zone in _zones(client):
        if len(out) >= ROWS:
            break
        answer = client.call("dnsrecord_find", [zone], {"sizelimit": ROWS})
        for entry in rows(answer):
            name = first(entry, "idnsname")
            texts = [t.strip().strip('"') for t in many(entry, "txtrecord")]
            ours = MARK in texts
            for key in sorted(entry):
                found = RECORD.match(key)
                if not found:
                    continue
                kind = found.group(1).upper()
                for value in many(entry, key):
                    out.append(
                        {
                            "id": f"{zone} {name} {kind} {value}",
                            "zone": zone,
                            "name": name,
                            "type": kind,
                            "value": value,
                            "opstend": ours,
                        }
                    )
    return out[:ROWS]


def hosts(client: Client, data: dict[str, Any], ctx: Context) -> list[dict[str, Any]]:
    found = rows(client.call("host_find", [], {"sizelimit": ROWS}))[:ROWS]
    out: list[dict[str, Any]] = [
        {
            "fqdn": first(h, "fqdn"),
            "enrolled": None,
            "waiting": None,
            "os": first(h, "nsosversion"),
            "description": first(h, "description"),
        }
        for h in found
    ]
    # host_find does not say whether a host has a keytab; host_show does.
    for start in range(0, len(out), BATCH):
        part = out[start : start + BATCH]
        calls: list[tuple[str, list[Any], dict[str, Any]]] = [
            ("host_show", [h["fqdn"]], {}) for h in part
        ]
        for row, shown in zip(
            part, client.batch(calls, ["has_keytab", "has_password"]), strict=False
        ):
            if shown.get("error"):
                continue
            entry = shown.get("result") or {}
            row["enrolled"] = flag(entry, "has_keytab")
            row["waiting"] = flag(entry, "has_password") and not row["enrolled"]
    return out


register(Action("status", read=True, run=status))
register(Action("people", read=True, run=people))
register(Action("groups", read=True, run=groups))
register(
    Action(
        "group-members", read=True, run=group_members, input=schema(["group"], group=EXISTING_GROUP)
    )
)
register(Action("dns-records", read=True, run=dns_records))
register(Action("hosts", read=True, run=hosts))


# Changing ----------------------------------------------------------------------------
# Each `effect` is the job's preview: one sentence, with the refusals `run` would make,
# and never a secret (the first password does not exist before `run`).


def _named(data: dict[str, Any]) -> str:
    return f"{data['first']} {data['last']}"


def person_add_effect(data: dict[str, Any], ctx: Context) -> str:
    return (
        f"Add the person {data['uid']} ({_named(data)}) with a one-time first password, "
        "shown once; the person chooses their own at the first sign-in."
    )


def person_add(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    options: dict[str, Any] = {"givenname": data["first"], "sn": data["last"], "random": True}
    if data.get("email"):
        options["mail"] = [data["email"]]
    entry = client.call("user_add", [data["uid"]], options)["result"]
    password = first(entry, "randompassword")
    if not password:
        raise IpaError(f"The Directory added {data['uid']} but gave no first password.")
    return {"uid": data["uid"], "name": _named(data), "password": password}


def _lockable(data: dict[str, Any], ctx: Context) -> str:
    uid = str(data["uid"])
    if uid == ctx.own_user:
        raise Refusal(f"{uid} is the account of this panel; the panel does not lock itself.")
    if uid in PROTECTED:
        raise Refusal(f"{uid} cannot be locked through the panel; use FreeIPA itself.")
    return uid


def person_lock_effect(data: dict[str, Any], ctx: Context) -> str:
    return f"Lock {_lockable(data, ctx)}: the person can no longer sign in."


def _switch(client: Client, method: str, uid: str, already: str) -> bool:
    """Lock or unlock; False when it already was so (FreeIPA says AlreadyActive/-Inactive)."""
    try:
        client.call(method, [uid])
    except IpaError as exc:
        if exc.name == already:
            return False
        raise
    return True


def _locked(client: Client, uid: str) -> bool:
    return flag(client.call("user_show", [uid], {"all": True})["result"], "nsaccountlock")


def _read_back_lock(client: Client, uid: str, locked: bool) -> None:
    """The Directory said yes; check it really is so (a lagging replica or a plugin can
    answer without carrying the change out)."""
    if _locked(client, uid) != locked:
        state = "still not locked" if locked else "still locked"
        raise IpaError(f"The Directory answered, but {uid} is {state}.")


def person_lock(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    uid = _lockable(data, ctx)
    changed = _switch(client, "user_disable", uid, "AlreadyInactive")
    _read_back_lock(client, uid, True)
    return {"uid": uid, "locked": True, "changed": changed}


def person_unlock_effect(data: dict[str, Any], ctx: Context) -> str:
    return f"Unlock {data['uid']}: the person can sign in again."


def person_unlock(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    changed = _switch(client, "user_enable", data["uid"], "AlreadyActive")
    _read_back_lock(client, data["uid"], False)
    return {"uid": data["uid"], "locked": False, "changed": changed}


FQDN = {
    "type": "string",
    "title": "Host name",
    "pattern": "^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?){1,6}$",
    "maxLength": 253,
}
HOST_NAME = re.compile(str(FQDN["pattern"]))


def _fqdn(data: dict[str, Any]) -> str:
    fqdn = str(data.get("fqdn", ""))
    if not HOST_NAME.fullmatch(fqdn) or len(fqdn) > 253:
        raise Refusal(f"{fqdn!r} is not a fully qualified host name in lower case.")
    return fqdn


def host_add_effect(data: dict[str, Any], ctx: Context) -> str:
    return (
        f"Add the host {_fqdn(data)} with a one-time password, shown once; the machine uses it "
        "once to join the Directory."
    )


def host_add(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    fqdn = _fqdn(data)
    # force: a machine that is about to join has no DNS record yet.
    answer = client.call("host_add", [fqdn], {"random": True, "force": True})
    entry = answer.get("result")
    password = first(entry, "randompassword") if isinstance(entry, dict) else ""
    if not password:
        raise IpaError(f"The Directory added {fqdn} but gave no one-time password.")
    return {"fqdn": fqdn, "otp": password}


def host_remove_effect(data: dict[str, Any], ctx: Context) -> str:
    fqdn = _fqdn(data)
    if fqdn == ctx.directory_host:
        raise Refusal(
            f"{fqdn} is the Directory server itself and cannot be removed through the panel."
        )
    return f"Remove the host {fqdn}: it is no longer part of the Directory."


def host_remove(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    fqdn = _fqdn(data)
    host_remove_effect(data, ctx)
    try:
        client.call("host_show", [fqdn])
    except IpaError as exc:
        if exc.name == "NotFound":
            return {"fqdn": fqdn, "removed": True, "changed": False}
        raise
    client.call("host_del", [fqdn], {"updatedns": False})
    try:
        client.call("host_show", [fqdn])
    except IpaError as exc:
        if exc.name == "NotFound":
            return {"fqdn": fqdn, "removed": True}
        raise
    raise IpaError(f"The Directory answered, but {fqdn} is still there.")


# FreeIPA's reasons (baseldap) when a member is already there or not there.
ALREADY = {"This entry is already a member", "This entry is not a member"}


def _membership(client: Client, method: str, data: dict[str, Any], done: str) -> dict[str, Any]:
    answer = client.call(method, [data["group"]], {"user": [data["uid"]]})
    failed = ((answer.get("failed") or {}).get("member") or {}).get("user") or []
    reasons = [str(f[1]) for f in failed if isinstance(f, list) and len(f) == 2]
    if any(r not in ALREADY for r in reasons):
        reason = "; ".join(r for r in reasons if r not in ALREADY)
        raise IpaError(
            f"The Directory refused {data['uid']} for the group {data['group']}: {reason}"
        )
    if failed and not reasons:
        raise IpaError(f"The Directory refused {data['uid']} for the group {data['group']}.")
    shown = client.call("group_show", [data["group"]], {"no_members": False})["result"]
    member = data["uid"] in many(shown, "member_user")
    if member != (done == "member"):
        state = "still in" if member else "still not in"
        raise IpaError(
            f"The Directory answered, but {data['uid']} is {state} the group {data['group']}."
        )
    return {"group": data["group"], "uid": data["uid"], done: True, "changed": not failed}


def group_add_member_effect(data: dict[str, Any], ctx: Context) -> str:
    return f"Add {data['uid']} to the group {data['group']}."


def group_add_member(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    return _membership(client, "group_add_member", data, "member")


def group_remove_member_effect(data: dict[str, Any], ctx: Context) -> str:
    return f"Remove {data['uid']} from the group {data['group']}."


def group_remove_member(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    return _membership(client, "group_remove_member", data, "removed")


def group_add_effect(data: dict[str, Any], ctx: Context) -> str:
    return f"Add the group {data['group']}, without members."


def group_add(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    options = {"description": data["description"]} if data.get("description") else {}
    client.call("group_add", [data["group"]], options)
    return {"group": data["group"]}


NAME = {"type": "string", "minLength": 1, "maxLength": 64}
EMAIL = {"type": "string", "title": "Email", "pattern": "^[^@\\s]+@[^@\\s]+$", "maxLength": 254}
DESCRIPTION = {"type": "string", "title": "Description", "maxLength": 200}
register(
    Action(
        "person-add",
        read=False,
        run=person_add,
        effect=person_add_effect,
        role="operator",
        secret=("password",),
        input=schema(
            ["uid", "first", "last"],
            uid=USER,
            first={**NAME, "title": "First name"},
            last={**NAME, "title": "Last name"},
            email=EMAIL,
        ),
    )
)
register(
    Action(
        "person-lock",
        read=False,
        run=person_lock,
        effect=person_lock_effect,
        role="operator",
        input=schema(["uid"], uid=USER),
    )
)
register(
    Action(
        "person-unlock",
        read=False,
        run=person_unlock,
        effect=person_unlock_effect,
        role="operator",
        input=schema(["uid"], uid=USER),
    )
)
register(
    Action(
        "group-add-member",
        read=False,
        run=group_add_member,
        effect=group_add_member_effect,
        role="operator",
        input=schema(["group", "uid"], group=EXISTING_GROUP, uid=USER),
    )
)
register(
    Action(
        "group-remove-member",
        read=False,
        run=group_remove_member,
        effect=group_remove_member_effect,
        role="operator",
        input=schema(["group", "uid"], group=EXISTING_GROUP, uid=USER),
    )
)
register(
    Action(
        "host-add",
        read=False,
        run=host_add,
        effect=host_add_effect,
        role="operator",
        secret=("otp",),
        input=schema(["fqdn"], fqdn=FQDN),
    )
)
register(
    Action(
        "host-remove",
        read=False,
        run=host_remove,
        effect=host_remove_effect,
        role="operator",
        input=schema(["fqdn"], fqdn=FQDN),
    )
)
register(
    Action(
        "group-add",
        read=False,
        run=group_add,
        effect=group_add_effect,
        role="admin",
        input=schema(["group"], group=GROUP, description=DESCRIPTION),
    )
)
