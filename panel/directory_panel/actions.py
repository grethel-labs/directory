"""The panel's actions: each one reads or changes the Directory through JSON-RPC."""

from __future__ import annotations

import base64
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit

from cryptography import x509

from directory_panel.ipa import Client, IpaError


class Refusal(Exception):  # noqa: N818 - a refusal for a person, not a fault
    """The panel refuses the request; the message says why."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Settings:
    """How a new or reset person gets in (the settings of the adapter)."""

    delivery: str = "password"  # password | link: the default of the form
    link_hours: float = 72.0  # how long a setup link is valid
    start_hours: float = 0.0  # how long a start password is valid; 0: until it is changed
    sign_in_url: str = ""  # https://<sign-in address>: where a setup link points


DELIVERIES = ("password", "link")
FLOW = "/if/flow/opstend-set-password/"  # the flow of the identity service (its contract)
UNTIL = "opstend-until"  # the deadline marker in a person's FreeIPA `userClass`


def _hours(env: Mapping[str, str], name: str, default: float, *, zero: bool) -> float:
    text = env.get(name, "").strip()
    if not text:
        return default
    try:
        value = float(text)
    except ValueError:
        raise Refusal(f"{name} is {text!r}; it is a number of hours.") from None
    if value < 0 or (value == 0 and not zero) or value > 24 * 365:
        raise Refusal(f"{name} is {text!r}; it is a number of hours above 0 and below a year.")
    return value


def settings_from(env: Mapping[str, str]) -> Settings:
    delivery = env.get("DIRECTORY_PANEL_DEFAULT_DELIVERY", "").strip() or "password"
    if delivery not in DELIVERIES:
        raise Refusal(f"DIRECTORY_PANEL_DEFAULT_DELIVERY is {delivery!r}; it is password or link.")
    return Settings(
        delivery=delivery,
        link_hours=_hours(env, "DIRECTORY_PANEL_LINK_HOURS", 72.0, zero=False),
        start_hours=_hours(env, "DIRECTORY_PANEL_START_PASSWORD_HOURS", 0.0, zero=True),
        sign_in_url=env.get("DIRECTORY_PANEL_SIGN_IN_URL", "").strip().rstrip("/"),
    )


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Context:
    own_user: str  # the FreeIPA user this panel signs in as
    directory_host: str = ""  # the Directory server, which the panel never removes
    settings: Settings = field(default_factory=Settings)
    clock: Callable[[], datetime] = utc_now


@dataclass(frozen=True)
class Action:
    id: str
    read: bool
    run: Callable[[Client, dict[str, Any], Context], Any]
    # Changing actions: the one sentence for the job's preview (OPSTEND_PREVIEW=1). It
    # checks the input like `run` would, without asking the Directory.
    effect: Callable[[dict[str, Any], Context], str] | None = None
    # Changing actions: refusals that need to read the Directory (never change it). They
    # run in the preview as well as before `run`, so the preview shows them too.
    check: Callable[[Client, dict[str, Any], Context], None] | None = None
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
# Groups that carry the Directory's rights without a role: OpsTend's applications (whose
# role is given to the group), FreeIPA's administrators, trust administrators and the
# old `editors`. The panel neither changes who is in them (directly or through a nested
# group) nor resets their members; a group or person holding any FreeIPA role neither.
PRIVILEGED_GROUPS = frozenset({"opstend-applications", "admins", "trust admins", "editors"})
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


def _delivery(data: dict[str, Any], ctx: Context) -> str:
    """`password` or `link`: what the form said, else the setting; a link needs an address."""
    way = str(data.get("delivery") or ctx.settings.delivery)
    if way == "link":
        parts = urlsplit(ctx.settings.sign_in_url)
        if parts.scheme != "https" or not parts.netloc or parts.path or parts.query:
            raise Refusal(
                "A setup link needs the sign-in address (https://<name>, without a path) in "
                "the setting DIRECTORY_PANEL_SIGN_IN_URL; it is not set right. "
                "Choose the start password instead, or set the address."
            )
    return way


def _until(way: str, ctx: Context) -> datetime | None:
    hours = ctx.settings.link_hours if way == "link" else ctx.settings.start_hours
    return ctx.clock() + timedelta(hours=hours) if hours > 0 else None


def _stamp(when: datetime) -> str:
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _when(way: str, ctx: Context) -> str:
    hours = ctx.settings.link_hours if way == "link" else ctx.settings.start_hours
    if hours <= 0:
        return "with no deadline"
    return f"valid for {hours:g} hours"


def _given(data: dict[str, Any], way: str, ctx: Context) -> str:
    if way == "link":
        return f"a setup link (valid for {ctx.settings.link_hours:g} hours), shown once"
    return f"a one-time start password ({_when(way, ctx)}), shown once"


def _issue(
    entry: dict[str, Any], who: tuple[str, str], way: str, until: datetime | None, ctx: Context
) -> dict[str, Any]:
    """What the job shows once: the start password or the setup link, and its deadline."""
    uid, name = who
    password = first(entry, "randompassword")
    if not password:
        raise IpaError(f"The Directory set {uid} up but gave no start password.")
    out: dict[str, Any] = {"uid": uid, "name": name, "delivery": way}
    if way == "link":
        out["link"] = f"{ctx.settings.sign_in_url}{FLOW}?" + urlencode(
            {"uid": uid, "code": password}
        )
    else:
        out["password"] = password
    if until is not None:
        out["expires"] = _stamp(until)
    return out


def _marker(ctx: Context, until: datetime | None) -> str | None:
    return None if until is None else f"{UNTIL}={_stamp(until)};issued={_stamp(ctx.clock())}"


def person_add_effect(data: dict[str, Any], ctx: Context) -> str:
    way = _delivery(data, ctx)
    return (
        f"Add the person {data['uid']} ({_named(data)}) with {_given(data, way, ctx)}; "
        "the person chooses their own password at the first sign-in."
    )


def person_add(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    way = _delivery(data, ctx)
    until = _until(way, ctx)
    options: dict[str, Any] = {"givenname": data["first"], "sn": data["last"], "random": True}
    if data.get("email"):
        options["mail"] = [data["email"]]
    if (mark := _marker(ctx, until)) is not None:
        options["userclass"] = [mark]
    entry = client.call("user_add", [data["uid"]], options)["result"]
    return _issue(entry, (data["uid"], _named(data)), way, until, ctx)


def _resettable(data: dict[str, Any], ctx: Context) -> str:
    uid = str(data["uid"])
    if uid == ctx.own_user:
        raise Refusal(f"{uid} is the account of this panel; the panel does not reset it.")
    if uid in PROTECTED:
        raise Refusal(f"{uid} cannot be reset through the panel; use FreeIPA itself.")
    return uid


def person_reset_effect(data: dict[str, Any], ctx: Context) -> str:
    uid = _resettable(data, ctx)
    way = _delivery(data, ctx)
    return (
        f"Reset the password of {uid}: the old password and every old link stop working; "
        f"the person gets {_given(data, way, ctx)} and chooses their own at the next sign-in."
    )


def _rights(entry: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The privileged groups and the FreeIPA roles an entry is in, directly or not."""
    groups = {*many(entry, "memberof_group"), *many(entry, "memberofindirect_group")}
    roles = {*many(entry, "memberof_role"), *many(entry, "memberofindirect_role")}
    privileged = {g for g in groups if g.strip().lower() in PRIVILEGED_GROUPS}
    return sorted(privileged), sorted(roles)


def _no_rights(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    """The person, unless they hold rights in the Directory. A reset hands the password to
    the operator: never the account of an application or a person with rights."""
    uid = _resettable(data, ctx)
    shown: dict[str, Any] = client.call("user_show", [uid], {"all": True, "no_members": False})[
        "result"
    ]
    privileged, roles = _rights(shown)
    if privileged or roles:
        held = ", ".join([*(f"group {g}" for g in privileged), *(f"role {r}" for r in roles)])
        raise Refusal(
            f"{uid} holds rights in the Directory ({held}): an administrator or the account "
            "of an application; the panel does not reset it. Use FreeIPA itself."
        )
    return shown


def person_reset_check(client: Client, data: dict[str, Any], ctx: Context) -> None:
    _no_rights(client, data, ctx)


def person_reset(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    uid = _resettable(data, ctx)
    way = _delivery(data, ctx)
    until = _until(way, ctx)
    shown = _no_rights(client, data, ctx)  # read again: right before the change
    classes = [c for c in many(shown, "userclass") if not c.startswith(f"{UNTIL}=")]
    wanted = [*classes, *([mark] if (mark := _marker(ctx, until)) else [])]
    options: dict[str, Any] = {"random": True}
    if wanted != many(shown, "userclass"):
        options["userclass"] = wanted  # ours replaced, the others kept
    entry = client.call("user_mod", [uid], options)["result"]
    name = " ".join(n for n in (first(shown, "givenname"), first(shown, "sn")) if n) or uid
    return _issue(entry, (uid, name), way, until, ctx)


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


def membership_check(client: Client, data: dict[str, Any], ctx: Context) -> None:
    """Refuse a group that carries rights: a privileged group, a group inside one (its
    members are in it too) or a group with a FreeIPA role. Its members are changed in
    FreeIPA itself, where an administrator signs for it."""
    named = str(data["group"])
    reasons: list[str] = []
    if named.strip().lower() in PRIVILEGED_GROUPS:
        reasons.append("it is one of its administrative groups")
    else:
        shown = client.call("group_show", [named], {"no_members": False})["result"]
        if first(shown, "cn").strip().lower() in PRIVILEGED_GROUPS:  # the same group, spelt so
            reasons.append("it is one of its administrative groups")
        within, roles = _rights(shown)
        reasons += [f"it is inside {g}" for g in within]
        reasons += [f"it holds the role {r}" for r in roles]
    if reasons:
        raise Refusal(
            f"The group {named} carries rights in the Directory ({'; '.join(reasons)}); the "
            "panel does not change its members. Use FreeIPA itself."
        )


def group_add_member_effect(data: dict[str, Any], ctx: Context) -> str:
    return f"Add {data['uid']} to the group {data['group']}."


def group_add_member(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    membership_check(client, data, ctx)  # again: right before the change
    return _membership(client, "group_add_member", data, "member")


def group_remove_member_effect(data: dict[str, Any], ctx: Context) -> str:
    return f"Remove {data['uid']} from the group {data['group']}."


def group_remove_member(client: Client, data: dict[str, Any], ctx: Context) -> dict[str, Any]:
    membership_check(client, data, ctx)  # again: right before the change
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
DELIVERY = {"type": "string", "title": "How the person gets in", "enum": list(DELIVERIES)}
register(
    Action(
        "person-add",
        read=False,
        run=person_add,
        effect=person_add_effect,
        role="operator",
        secret=("password", "link"),
        input=schema(
            ["uid", "first", "last"],
            uid=USER,
            first={**NAME, "title": "First name"},
            last={**NAME, "title": "Last name"},
            email=EMAIL,
            delivery=DELIVERY,
        ),
    )
)
register(
    Action(
        "person-reset",
        read=False,
        run=person_reset,
        effect=person_reset_effect,
        check=person_reset_check,
        role="operator",
        secret=("password", "link"),
        input=schema(["uid"], uid=USER, delivery=DELIVERY),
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
        check=membership_check,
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
        check=membership_check,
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
