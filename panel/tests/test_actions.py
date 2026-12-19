"""Every panel action against the fake FreeIPA, through the command line's envelope."""

from __future__ import annotations

import json
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator

from directory_panel.actions import ACTIONS, LIST, ROWS
from directory_panel.cli import execute
from fake_ipa import PANEL_DN, PANEL_USER, PASSWORD, URL, FakeIPA
from test_adapter import ADAPTER

ENV = {
    "OPSTEND_DIRECTORY_URL": URL,
    "OPSTEND_DIRECTORY_BIND_DN": PANEL_DN,
    "OPSTEND_DIRECTORY_TOKEN": PASSWORD,
    "OPSTEND_DIRECTORY_BASE_DN": "dc=ipa,dc=example,dc=org",
}


def run(
    ipa: FakeIPA, action: str, data: dict[str, Any] | None = None, *, preview: bool = False
) -> tuple[dict[str, Any], int]:
    env = {**ENV, "OPSTEND_PREVIEW": "1"} if preview else ENV
    stdin = json.dumps(data) if data is not None else ""
    return execute(action, stdin, env, transport=ipa.transport())


def ok(ipa: FakeIPA, action: str, data: dict[str, Any] | None = None) -> Any:
    envelope, code = run(ipa, action, data)
    assert code == 0, envelope
    return envelope["data"]


def refused(ipa: FakeIPA, action: str, data: dict[str, Any] | None = None) -> str:
    envelope, code = run(ipa, action, data)
    assert code == 1
    assert set(envelope) == {"format", "error"}
    return str(envelope["error"])


# The code and the adapter say the same ----------------------------------------------


def test_the_adapter_lists_exactly_the_actions_of_the_code() -> None:
    adapter = {a["id"]: a for a in yaml.safe_load(ADAPTER.read_text())["actions"]}
    assert set(adapter) == set(ACTIONS)
    for name, action in ACTIONS.items():
        declared = adapter[name]
        assert bool(declared.get("read")) == action.read, name
        assert declared.get("role") == action.role, name
        assert tuple(declared.get("secret", ())) == action.secret, name
        assert bool(declared.get("preview")) == (action.effect is not None), name
        assert declared.get("input") == action.input, name


@pytest.mark.parametrize("name", sorted(n for n, a in ACTIONS.items() if a.input))
def test_the_panels_input_check_agrees_with_json_schema(name: str) -> None:
    from directory_panel.schema import problems

    schema = ACTIONS[name].input
    assert schema is not None
    samples: list[dict[str, Any]] = [
        {},
        {"uid": "alice", "group": "staff", "first": "A", "last": "B"},
        {"uid": "Alice", "group": "staff"},
        {"uid": "alice", "group": "staff", "more": "x"},
        {"uid": "x" * 40, "group": "-bad"},
        {"uid": "alice", "group": "staff", "first": "", "last": "B", "email": "nope"},
        {"uid": "alice", "group": "staff", "first": "A", "last": "B", "email": "a@example.org"},
    ]
    for sample in samples:
        expected = Draft202012Validator(schema).is_valid(sample)
        assert (problems(schema, sample) == []) == expected, sample


# Reading ----------------------------------------------------------------------------


def test_status() -> None:
    data = ok(FakeIPA.sample(), "status")
    assert data == {
        "realm": "IPA.EXAMPLE.ORG",
        "server": "ipa.example.org",
        "address": "https://ipa.example.org/ipa/ui/",
        "version": "4.12.2",
        "account": PANEL_USER,
        "people": 4,
        "people_truncated": False,
        "groups": 3,
        "groups_truncated": False,
        "hosts": 2,
        "hosts_truncated": False,
        "dns_records": 5,
        "dns_truncated": False,
        "ca_expires": "2046-05-01T12:00:00Z",
        "replication_ok": True,
    }


def test_status_leaves_out_what_the_directory_does_not_tell() -> None:
    ipa = FakeIPA.sample()
    no = (2100, "ACIError", "Insufficient access: no read access")
    ipa.refuse = {"ca_show": no, "topologysuffix_verify": no, "dnszone_find": no}
    data = ok(ipa, "status")
    assert data["ca_expires"] is None
    assert data["replication_ok"] is None
    assert data["dns_records"] is None
    assert data["people"] == 4


def test_people() -> None:
    data = ok(FakeIPA.sample(), "people")
    assert next(p for p in data if p["uid"] == "alice") == {
        "uid": "alice",
        "name": "Alice Example",
        "email": "alice@example.org",
        "locked": False,
        "groups": ["staff"],
    }
    assert [p["uid"] for p in data if p["locked"]] == ["bob"]


def test_groups_count_members_and_cut_long_lists() -> None:
    ipa = FakeIPA.sample()
    for n in range(LIST + 5):
        ipa.add_user(f"u{n:02}", "U", str(n), groups=["staff"])
    staff = next(g for g in ok(ipa, "groups") if g["name"] == "staff")
    assert staff["members"] == LIST + 7  # alice, the new ones and the group admins
    assert staff["subgroups"] == ["admins"]
    assert len(staff["users"]) == LIST + 1
    assert staff["users"][-1] == "… 6 more"
    assert staff["description"] == "People of the house"


def test_group_members_lists_direct_and_indirect_ones() -> None:
    data = ok(FakeIPA.sample(), "group-members", {"group": "staff"})
    assert data == [
        {"name": "alice", "kind": "user", "direct": True},
        {"name": "admins", "kind": "group", "direct": True},
        {"name": "admin", "kind": "user", "direct": False},
    ]
    assert refused(FakeIPA.sample(), "group-members", {"group": "nobody"}) == (
        "nobody: group not found"
    )


def test_dns_records_mark_what_opstend_made() -> None:
    data = ok(FakeIPA.sample(), "dns-records")
    marked = {(r["name"], r["type"]) for r in data if r["opstend"]}
    assert marked == {("app", "A"), ("app", "TXT")}
    assert {"zone": "example.org.", "name": "@", "type": "NS", "value": "ipa.example.org.",
            "opstend": False, "id": "example.org. @ NS ipa.example.org."} in data  # fmt: skip
    assert any(r["type"] == "PTR" and r["zone"] == "2.0.192.in-addr.arpa." for r in data)
    assert len({r["id"] for r in data}) == len(data)


def test_hosts_say_whether_they_are_enrolled() -> None:
    data = ok(FakeIPA.sample(), "hosts")
    assert data == [
        {"fqdn": "client.example.org", "enrolled": False, "waiting": True, "os": "",
         "description": ""},
        {"fqdn": "ipa.example.org", "enrolled": True, "waiting": False, "os": "10.1",
         "description": ""},
    ]  # fmt: skip


def test_large_directories_are_cut_at_2000_rows_and_said_so() -> None:
    ipa = FakeIPA.sample()
    for n in range(ROWS + 100):
        ipa.add_user(f"p{n:05}", "P", str(n))
    assert len(ok(ipa, "people")) == ROWS
    status = ok(ipa, "status")
    assert status["people"] == ROWS + 104
    assert status["people_truncated"] is True
    assert status["groups_truncated"] is False


def test_a_server_limit_below_the_count_is_said_as_truncated() -> None:
    ipa = FakeIPA.sample()
    ipa.server_limit = 3
    status = ok(ipa, "status")
    assert status["people"] == 3
    assert status["people_truncated"] is True


def test_reading_actions_have_no_effect_to_preview() -> None:
    envelope, code = run(FakeIPA.sample(), "people", preview=True)
    assert code == 0
    assert "effect" in envelope


# Changing ---------------------------------------------------------------------------


def test_person_add_returns_the_first_password_only_in_its_secret_key() -> None:
    ipa = FakeIPA.sample()
    new = {"uid": "carol", "first": "Carol", "last": "Example", "email": "carol@example.org"}
    preview, code = run(ipa, "person-add", new, preview=True)
    assert code == 0
    assert "carol" in preview["effect"]
    assert "carol" not in ipa.users
    envelope, code = run(ipa, "person-add", new)
    assert code == 0
    [password] = ipa.random_passwords
    assert envelope["data"] == {
        "uid": "carol",
        "name": "Carol Example",
        "delivery": "password",
        "password": password,
    }
    assert ACTIONS["person-add"].secret == ("password", "link")
    assert ipa.users["carol"]["mail"] == "carol@example.org"
    method, args, options = ipa.calls[-1]
    assert (method, args) == ("user_add", ["carol"])
    assert options == {"givenname": "Carol", "sn": "Example", "random": True,
                       "mail": ["carol@example.org"]}  # fmt: skip


def test_person_add_of_a_taken_name_says_what_freeipa_said() -> None:
    new = {"uid": "alice", "first": "Alice", "last": "Again"}
    assert refused(FakeIPA.sample(), "person-add", new) == 'user with name "alice" already exists'


def test_without_the_privilege_freeipa_s_words_are_shown() -> None:
    ipa = FakeIPA.sample()
    ipa.refuse["user_add"] = (
        2100,
        "ACIError",
        "Insufficient access: Insufficient 'add' privilege to add the entry "
        "'uid=dave,cn=users,cn=accounts,dc=ipa,dc=example,dc=org'.",
    )
    said = refused(ipa, "person-add", {"uid": "dave", "first": "D", "last": "E"})
    assert said.startswith("Insufficient access: Insufficient 'add' privilege")


def test_lock_and_unlock() -> None:
    ipa = FakeIPA.sample()
    assert ok(ipa, "person-lock", {"uid": "alice"}) == {
        "uid": "alice",
        "locked": True,
        "changed": True,
    }
    assert ipa.users["alice"]["nsaccountlock"] is True
    assert ok(ipa, "person-lock", {"uid": "alice"})["changed"] is False
    assert ok(ipa, "person-unlock", {"uid": "alice"})["changed"] is True
    assert ipa.users["alice"]["nsaccountlock"] is False
    assert refused(ipa, "person-unlock", {"uid": "ghost"}) == "ghost: user not found"


@pytest.mark.parametrize("uid", [PANEL_USER, "admin", "opstend"])
def test_the_panel_does_not_lock_itself_or_admin(uid: str) -> None:
    ipa = FakeIPA.sample()
    if uid not in ipa.users:
        ipa.add_user(uid, "OpsTend", "Fleet")  # OpsTend's own account
    envelope, code = run(ipa, "person-lock", {"uid": uid}, preview=True)
    assert code == 1
    assert uid in envelope["error"]
    said = refused(ipa, "person-lock", {"uid": uid})
    assert uid in said
    assert ipa.calls == []
    assert ipa.users[uid]["nsaccountlock"] is False


def test_group_membership() -> None:
    ipa = FakeIPA.sample()
    change = {"group": "staff", "uid": "bob"}
    preview, _ = run(ipa, "group-add-member", change, preview=True)
    assert preview["effect"] == "Add bob to the group staff."
    assert ok(ipa, "group-add-member", change)["changed"] is True
    assert "bob" in ipa.groups["staff"]["member_user"]
    assert ok(ipa, "group-add-member", change)["changed"] is False
    assert ok(ipa, "group-remove-member", change)["changed"] is True
    assert "bob" not in ipa.groups["staff"]["member_user"]
    assert ok(ipa, "group-remove-member", change)["changed"] is False


def test_a_lock_the_directory_did_not_carry_out_fails() -> None:
    ipa = FakeIPA.sample()
    ipa.ignore = {"user_disable", "user_enable"}
    assert refused(ipa, "person-lock", {"uid": "alice"}) == (
        "The Directory answered, but alice is still not locked."
    )
    assert refused(ipa, "person-unlock", {"uid": "bob"}) == (
        "The Directory answered, but bob is still locked."
    )


def test_a_membership_the_directory_did_not_carry_out_fails() -> None:
    ipa = FakeIPA.sample()
    ipa.ignore = {"group_add_member", "group_remove_member"}
    assert refused(ipa, "group-add-member", {"group": "staff", "uid": "bob"}) == (
        "The Directory answered, but bob is still not in the group staff."
    )
    assert refused(ipa, "group-remove-member", {"group": "staff", "uid": "alice"}) == (
        "The Directory answered, but alice is still in the group staff."
    )


def test_groups_with_a_space_in_their_name_take_members() -> None:
    ipa = FakeIPA.sample()
    ipa.groups["trust admins"] = {"description": "Trusts administrators group"}
    assert ok(ipa, "group-add-member", {"group": "trust admins", "uid": "alice"})["changed"]
    assert "alice" in ipa.groups["trust admins"]["member_user"]
    # A new group still gets a name without spaces.
    _, code = run(ipa, "group-add", {"group": "new group"})
    assert code != 0


def test_group_membership_refusals_say_why() -> None:
    ipa = FakeIPA.sample()
    said = refused(ipa, "group-add-member", {"group": "staff", "uid": "ghost"})
    assert said == "The Directory refused ghost for the group staff: no such entry"
    said = refused(ipa, "group-add-member", {"group": "nobody", "uid": "alice"})
    assert said == "nobody: group not found"


def test_group_add() -> None:
    ipa = FakeIPA.sample()
    assert ok(ipa, "group-add", {"group": "kitchen", "description": "Cooks"}) == {
        "group": "kitchen"
    }
    assert ipa.groups["kitchen"]["description"] == "Cooks"
    assert refused(ipa, "group-add", {"group": "kitchen"}) == (
        'group with name "kitchen" already exists'
    )
    assert ACTIONS["group-add"].role == "admin"


def test_a_session_that_ends_during_an_action_is_renewed_once() -> None:
    ipa = FakeIPA.sample()
    ipa.expire = 1
    ok(ipa, "person-lock", {"uid": "alice"})
    assert ipa.logins == 2


# Hosts -------------------------------------------------------------------------------


def test_host_add_gives_a_one_time_password_only_in_its_secret_key() -> None:
    ipa = FakeIPA.sample()
    new = {"fqdn": "ws-main.example.org"}
    preview, code = run(ipa, "host-add", new, preview=True)
    assert code == 0
    assert "ws-main.example.org" in preview["effect"]
    assert "ws-main.example.org" not in ipa.hosts
    envelope, code = run(ipa, "host-add", new)
    assert code == 0
    [otp] = ipa.random_passwords
    assert envelope["data"] == {"fqdn": "ws-main.example.org", "otp": otp}
    assert ACTIONS["host-add"].secret == ("otp",)
    assert ACTIONS["host-add"].role == "operator"
    assert ipa.hosts["ws-main.example.org"] == {"has_keytab": False, "has_password": True}
    method, args, options = ipa.calls[-1]
    assert (method, args) == ("host_add", ["ws-main.example.org"])
    assert options == {"random": True, "force": True}  # the VM is not in DNS before it joins
    listed = ok(ipa, "hosts")
    assert {
        k: v
        for r in listed
        if r["fqdn"] == "ws-main.example.org"
        for k, v in r.items()
        if k in ("fqdn", "enrolled", "waiting")
    } == {"fqdn": "ws-main.example.org", "enrolled": False, "waiting": True}


def test_host_add_of_a_taken_name_says_what_freeipa_said() -> None:
    said = refused(FakeIPA.sample(), "host-add", {"fqdn": "client.example.org"})
    assert said == 'host with name "client.example.org" already exists'


def test_host_add_without_the_privilege_shows_freeipa_s_words() -> None:
    ipa = FakeIPA.sample()
    ipa.refuse["host_add"] = (
        2100,
        "ACIError",
        "Insufficient access: Insufficient 'add' privilege to add the entry",
    )
    assert refused(ipa, "host-add", {"fqdn": "ws-x.example.org"}).startswith("Insufficient access")


def test_host_add_answer_without_a_password_is_an_error() -> None:
    ipa = FakeIPA.sample()
    ipa.ignore.add("host_add")
    assert "no one-time password" in refused(ipa, "host-add", {"fqdn": "ws-y.example.org"})


def test_host_remove() -> None:
    ipa = FakeIPA.sample()
    assert ok(ipa, "host-remove", {"fqdn": "client.example.org"}) == {
        "fqdn": "client.example.org",
        "removed": True,
    }
    assert "client.example.org" not in ipa.hosts
    assert ACTIONS["host-remove"].role == "operator"
    method, args, _options = ipa.calls[-1]
    assert (method, args) == ("host_show", ["client.example.org"])  # read back: it is gone
    assert ("host_del", ["client.example.org"], {"updatedns": False}) in ipa.calls
    assert ok(ipa, "host-remove", {"fqdn": "client.example.org"}) == {
        "fqdn": "client.example.org",
        "removed": True,
        "changed": False,
    }  # already gone


def test_the_directory_server_cannot_be_removed_through_the_panel() -> None:
    ipa = FakeIPA.sample()
    assert "cannot be removed" in refused(ipa, "host-remove", {"fqdn": "ipa.example.org"})
    assert "ipa.example.org" in ipa.hosts
    _preview, code = run(ipa, "host-remove", {"fqdn": "ipa.example.org"}, preview=True)
    assert code == 1


def test_host_names_are_checked() -> None:
    for bad in (
        "ws-main",
        "WS.example.org",
        "a b.example.org",
        "ws..example.org",
        "-ws.example.org",
    ):
        _envelope, code = run(FakeIPA.sample(), "host-add", {"fqdn": bad})
        assert code == 1, bad
