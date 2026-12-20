"""A new or reset person gets a start password (the default) or a setup link; both can
have a deadline; nothing secret is outside the result's secret keys."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

from directory_panel.actions import ACTIONS
from directory_panel.cli import execute
from fake_ipa import FakeIPA
from test_actions import ENV, refused

SIGN_IN = {"DIRECTORY_PANEL_SIGN_IN_URL": "https://auth.example.org"}
NOW = "2026-12-20T10:00:00+00:00"
NEW = {"uid": "carol", "first": "Carol", "last": "Example"}


def run(
    ipa: FakeIPA,
    action: str,
    data: dict[str, Any],
    *,
    env: dict[str, str] | None = None,
    preview: bool = False,
    now: str = NOW,
) -> tuple[dict[str, Any], int]:
    merged = {**ENV, **(env or {})}
    if preview:
        merged["OPSTEND_PREVIEW"] = "1"
    clock = lambda: datetime.fromisoformat(now)  # noqa: E731
    return execute(action, json.dumps(data), merged, transport=ipa.transport(), clock=clock)


def marker(ipa: FakeIPA, uid: str) -> dict[str, str]:
    (value,) = [v for v in ipa.users[uid]["userclass"] if v.startswith("opstend-until=")]
    return dict(part.split("=", 1) for part in value.split(";"))


def test_the_default_is_a_start_password_without_a_deadline() -> None:
    ipa = FakeIPA.sample()
    envelope, code = run(ipa, "person-add", NEW)
    assert code == 0
    [password] = ipa.random_passwords
    assert envelope["data"] == {
        "uid": "carol",
        "name": "Carol Example",
        "delivery": "password",
        "password": password,
    }
    assert "userclass" not in ipa.users["carol"]


def test_a_link_carries_the_name_and_the_start_password_and_has_a_deadline() -> None:
    ipa = FakeIPA.sample()
    env = SIGN_IN
    envelope, code = run(ipa, "person-add", {**NEW, "delivery": "link"}, env=env)
    assert code == 0
    data = envelope["data"]
    assert set(data) == {"uid", "name", "delivery", "link", "expires"}
    assert data["delivery"] == "link"
    assert "password" not in data
    parts = urlsplit(data["link"])
    assert (parts.scheme, parts.netloc) == ("https", "auth.example.org")
    assert parts.path == "/if/flow/opstend-set-password/"
    assert parse_qs(parts.query) == {"uid": ["carol"], "code": [ipa.random_passwords[0]]}
    assert data["expires"] == "2026-12-23T10:00:00Z"  # 72 hours
    assert marker(ipa, "carol") == {
        "opstend-until": "2026-12-23T10:00:00Z",
        "issued": "2026-12-20T10:00:00Z",
    }


def test_the_deadline_is_a_setting_for_a_link_and_for_a_start_password() -> None:
    ipa = FakeIPA.sample()
    env = {
        **SIGN_IN,
        "DIRECTORY_PANEL_LINK_HOURS": "1.5",
        "DIRECTORY_PANEL_START_PASSWORD_HOURS": "24",
    }
    envelope, _ = run(ipa, "person-add", {**NEW, "delivery": "link"}, env=env)
    assert envelope["data"]["expires"] == "2026-12-20T11:30:00Z"
    envelope, _ = run(ipa, "person-add", {**NEW, "uid": "dave"}, env=env)
    assert envelope["data"]["expires"] == "2026-12-21T10:00:00Z"
    assert marker(ipa, "dave")["opstend-until"] == "2026-12-21T10:00:00Z"


def test_the_default_way_is_a_setting_and_the_form_can_choose_the_other() -> None:
    ipa = FakeIPA.sample()
    env = {**SIGN_IN, "DIRECTORY_PANEL_DEFAULT_DELIVERY": "link"}
    envelope, _ = run(ipa, "person-add", NEW, env=env)
    assert envelope["data"]["delivery"] == "link"
    envelope, _ = run(ipa, "person-add", {**NEW, "uid": "dave", "delivery": "password"}, env=env)
    assert envelope["data"]["delivery"] == "password"
    assert "password" in envelope["data"]


def test_a_link_without_the_sign_in_address_is_refused_before_anything_is_made() -> None:
    ipa = FakeIPA.sample()
    said = refused_with(ipa, "person-add", {**NEW, "delivery": "link"})
    assert "sign-in address" in said
    assert "carol" not in ipa.users
    for bad in ("http://auth.example.org", "https://auth.example.org/x", "auth.example.org"):
        env = {"DIRECTORY_PANEL_SIGN_IN_URL": bad}
        assert "sign-in address" in refused_with(
            ipa, "person-add", {**NEW, "delivery": "link"}, env
        )
    assert "carol" not in ipa.users


def test_wrong_settings_are_said() -> None:
    ipa = FakeIPA.sample()
    for name, value in (
        ("DIRECTORY_PANEL_DEFAULT_DELIVERY", "mail"),
        ("DIRECTORY_PANEL_LINK_HOURS", "0"),
        ("DIRECTORY_PANEL_LINK_HOURS", "soon"),
        ("DIRECTORY_PANEL_START_PASSWORD_HOURS", "-1"),
    ):
        assert name in refused_with(ipa, "person-add", NEW, {name: value})


def refused_with(
    ipa: FakeIPA, action: str, data: dict[str, Any], env: dict[str, str] | None = None
) -> str:
    envelope, code = run(ipa, action, data, env=env)
    assert code == 1
    assert set(envelope) == {"format", "error"}
    return str(envelope["error"])


def test_a_reset_gives_a_new_start_password_and_forgets_the_old_deadline() -> None:
    ipa = FakeIPA.sample()
    ipa.users["alice"]["userclass"] = [
        "staff",
        "opstend-until=2026-01-01T00:00:00Z;issued=2025-12-29T00:00:00Z",
    ]
    envelope, code = run(ipa, "person-reset", {"uid": "alice"})
    assert code == 0
    [password] = ipa.random_passwords
    assert envelope["data"] == {
        "uid": "alice",
        "name": "Alice Example",
        "delivery": "password",
        "password": password,
    }
    assert ipa.users["alice"]["userclass"] == ["staff"]  # others stay, the old marker goes
    method, args, options = ipa.calls[-1]
    assert (method, args) == ("user_mod", ["alice"])
    assert options["random"] is True


def test_a_reset_can_give_a_link() -> None:
    ipa = FakeIPA.sample()
    env = SIGN_IN
    envelope, code = run(ipa, "person-reset", {"uid": "alice", "delivery": "link"}, env=env)
    assert code == 0
    assert parse_qs(urlsplit(envelope["data"]["link"]).query)["uid"] == ["alice"]
    assert marker(ipa, "alice")["issued"] == "2026-12-20T10:00:00Z"
    # a new link ends the old one: the start password it carries is another one now
    envelope2, _ = run(ipa, "person-reset", {"uid": "alice", "delivery": "link"}, env=env)
    first = parse_qs(urlsplit(envelope["data"]["link"]).query)["code"]
    second = parse_qs(urlsplit(envelope2["data"]["link"]).query)["code"]
    assert first != second


def test_a_reset_of_the_protected_and_of_the_panel_s_own_account_is_refused() -> None:
    ipa = FakeIPA.sample()
    for uid in ("admin", "opstend", "opstend-directory-panel"):
        ipa.add_user(uid, "X", "Y")
        said = refused(ipa, "person-reset", {"uid": uid})
        assert "reset" in said
    assert ipa.random_passwords == []


def test_a_reset_of_another_application_s_account_or_an_administrator_is_refused() -> None:
    # A reset hands its password to the operator: never for an account another application
    # signs in with (it would get that application's rights and stop it), nor for an
    # administrator of the Directory.
    ipa = FakeIPA.sample()
    for uid, group in (("opstend-identity", "opstend-applications"), ("root2", "admins")):
        ipa.add_user(uid, "X", "Y", groups=[group])
        said = refused(ipa, "person-reset", {"uid": uid})
        assert "reset" in said
    assert ipa.random_passwords == []
    assert not any(method == "user_mod" for method, _, _ in ipa.calls)


def test_a_reset_of_a_name_that_does_not_exist_says_what_freeipa_said() -> None:
    assert refused(FakeIPA.sample(), "person-reset", {"uid": "nobody"}) == "nobody: user not found"


def test_the_preview_says_what_will_happen_and_holds_no_secret() -> None:
    ipa = FakeIPA.sample()
    env = SIGN_IN
    for action, data in (
        ("person-add", {**NEW, "delivery": "link"}),
        ("person-reset", {"uid": "alice", "delivery": "link"}),
        ("person-add", NEW),
        ("person-reset", {"uid": "alice"}),
    ):
        envelope, code = run(ipa, action, data, env=env, preview=True)
        assert code == 0
        text = envelope["effect"]
        assert data["uid"] in text
        assert ("setup link" in text) == (data.get("delivery") == "link")
    assert ipa.random_passwords == []
    assert "carol" not in ipa.users


def test_a_link_and_a_password_are_secret_results() -> None:
    assert ACTIONS["person-add"].secret == ("password", "link")
    assert ACTIONS["person-reset"].secret == ("password", "link")


def test_no_secret_is_in_an_error_or_in_what_freeipa_said() -> None:
    ipa = FakeIPA.sample()
    ipa.refuse["user_mod"] = (2100, "ACIError", "Insufficient access")
    said = refused(ipa, "person-reset", {"uid": "alice"})
    assert said == "Insufficient access"
    assert ipa.random_passwords == []
