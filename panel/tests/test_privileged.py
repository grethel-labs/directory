"""The panel never changes who holds the Directory's rights: no membership change in a
group that carries them (directly, through a nested group or through a FreeIPA role), and
no reset of a person who holds them. Refused in the preview and when run."""

from __future__ import annotations

import json
from typing import Any

import pytest

from directory_panel.cli import execute
from fake_ipa import FakeIPA
from test_actions import ENV

PRIVILEGED = ("opstend-applications", "admins", "trust admins", "editors")


def lab() -> FakeIPA:
    ipa = FakeIPA.sample()
    ipa.groups["opstend-applications"] = {"member_user": ["opstend-directory-panel"]}
    ipa.groups["trust admins"] = {"description": "Trusts administrators group"}
    ipa.groups["editors"] = {"description": "Limited admins who can edit other users"}
    ipa.roles["OpsTend applications"] = {"member_group": ["opstend-applications"]}
    ipa.add_user("dave", "Dave", "Example")
    return ipa


def call(ipa: FakeIPA, action: str, data: dict[str, Any], *, preview: bool) -> tuple[Any, int]:
    env = {**ENV, "OPSTEND_PREVIEW": "1"} if preview else ENV
    return execute(action, json.dumps(data), env, transport=ipa.transport())


def changes(ipa: FakeIPA) -> list[str]:
    reads = {"group_show", "user_show", "batch"}
    return [m for m, _, _ in ipa.calls if m not in reads]


def assert_refused(ipa: FakeIPA, action: str, data: dict[str, Any], *words: str) -> None:
    before = json.dumps([ipa.groups, ipa.users, ipa.roles], sort_keys=True)
    for preview in (True, False):
        envelope, code = call(ipa, action, data, preview=preview)
        assert code == 1, (preview, envelope)
        assert set(envelope) == {"format", "error"}, envelope
        for word in words:
            assert word in envelope["error"], (preview, envelope["error"])
    assert changes(ipa) == []
    assert ipa.random_passwords == []
    assert json.dumps([ipa.groups, ipa.users, ipa.roles], sort_keys=True) == before


@pytest.mark.parametrize("group", PRIVILEGED)
@pytest.mark.parametrize("action", ["group-add-member", "group-remove-member"])
def test_no_membership_change_in_a_privileged_group(action: str, group: str) -> None:
    ipa = lab()
    uid = "dave" if action == "group-add-member" else "admin"
    ipa.groups[group].setdefault("member_user", []).append("admin")
    assert_refused(ipa, action, {"group": group, "uid": uid}, group, "FreeIPA itself")


@pytest.mark.parametrize("action", ["group-add-member", "group-remove-member"])
@pytest.mark.parametrize("top", ["admins", "opstend-applications"])
def test_no_membership_change_in_a_group_nested_in_a_privileged_one(action: str, top: str) -> None:
    ipa = lab()
    # ops is a member of top, deep a member of ops: their members are in top too.
    ipa.groups["ops"] = {"member_user": ["admin"]}
    ipa.groups["deep"] = {"member_user": ["admin"]}
    ipa.groups[top].setdefault("member_group", []).append("ops")
    ipa.groups["ops"]["member_group"] = ["deep"]
    uid = "dave" if action == "group-add-member" else "admin"
    for group in ("ops", "deep"):
        assert_refused(ipa, action, {"group": group, "uid": uid}, group, top)


@pytest.mark.parametrize("action", ["group-add-member", "group-remove-member"])
def test_no_membership_change_in_a_group_that_holds_a_role(action: str) -> None:
    ipa = lab()
    ipa.groups["helpdesk"] = {"member_user": ["admin"]}
    ipa.groups["juniors"] = {"member_user": ["admin"]}
    ipa.groups["helpdesk"]["member_group"] = ["juniors"]
    ipa.roles["helpdesk"] = {"member_group": ["helpdesk"]}
    uid = "dave" if action == "group-add-member" else "admin"
    for group in ("helpdesk", "juniors"):
        assert_refused(ipa, action, {"group": group, "uid": uid}, group, "role")


def test_ordinary_groups_still_take_and_lose_members_with_a_preview() -> None:
    ipa = lab()
    # admins being a member of staff gives staff's members nothing of admins.
    assert ipa.groups["staff"]["member_group"] == ["admins"]
    envelope, code = call(ipa, "group-add-member", {"group": "staff", "uid": "dave"}, preview=True)
    assert code == 0
    assert envelope == {"format": 1, "effect": "Add dave to the group staff."}
    assert "dave" not in ipa.groups["staff"]["member_user"]
    envelope, code = call(ipa, "group-add-member", {"group": "staff", "uid": "dave"}, preview=False)
    assert code == 0, envelope
    assert "dave" in ipa.groups["staff"]["member_user"]
    envelope, code = call(
        ipa, "group-remove-member", {"group": "staff", "uid": "dave"}, preview=False
    )
    assert code == 0, envelope
    assert "dave" not in ipa.groups["staff"]["member_user"]


@pytest.mark.parametrize("group", ["opstend-applications", "admins"])
def test_the_reset_preview_refuses_members_of_a_privileged_group(group: str) -> None:
    ipa = lab()
    ipa.add_user("app2", "X", "Y", groups=[group])
    assert_refused(ipa, "person-reset", {"uid": "app2"}, "app2", "FreeIPA itself")


def test_the_reset_refuses_members_through_a_nested_group_and_role_holders() -> None:
    ipa = lab()
    ipa.groups["ops"] = {"member_user": ["olga"]}
    ipa.groups["admins"].setdefault("member_group", []).append("ops")
    ipa.add_user("olga", "Olga", "Example")
    ipa.add_user("rita", "Rita", "Example")
    ipa.roles["helpdesk"] = {"member_user": ["rita"]}
    ipa.add_user("gus", "Gus", "Example", groups=["helpers"])
    ipa.roles["helpers"] = {"member_group": ["helpers"]}
    for uid in ("olga", "rita", "gus"):
        assert_refused(ipa, "person-reset", {"uid": uid, "delivery": "password"}, uid)


def test_a_plain_person_can_still_be_reset_after_a_preview() -> None:
    ipa = lab()
    envelope, code = call(ipa, "person-reset", {"uid": "dave"}, preview=True)
    assert code == 0, envelope
    assert "dave" in envelope["effect"]
    assert ipa.random_passwords == []
    envelope, code = call(ipa, "person-reset", {"uid": "dave"}, preview=False)
    assert code == 0, envelope
    assert envelope["data"]["password"] == ipa.random_passwords[-1]
