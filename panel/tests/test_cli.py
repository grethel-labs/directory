"""The command line: one action per call, JSON in on stdin, the panel v1 envelope out."""

from __future__ import annotations

import json
from typing import Any

import pytest

from directory_panel.actions import Action, Context, Refusal
from directory_panel.cli import ENV_URL, execute, main
from directory_panel.ipa import Client
from fake_ipa import PANEL_DN, PASSWORD, URL, FakeIPA

ENV = {
    "OPSTEND_DIRECTORY_URL": URL,
    "OPSTEND_DIRECTORY_BIND_DN": PANEL_DN,
    "OPSTEND_DIRECTORY_TOKEN": PASSWORD,
    "OPSTEND_DIRECTORY_BASE_DN": "dc=ipa,dc=example,dc=org",
}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["uid"],
    "properties": {"uid": {"type": "string", "pattern": "^[a-z][a-z-]*$"}},
}


def lock(client: Client, data: dict[str, Any], ctx: Context) -> Any:
    return client.call("user_disable", [data["uid"]])["value"]


def effect(data: dict[str, Any], ctx: Context) -> str:
    if data["uid"] == ctx.own_user:
        raise Refusal("Not the panel's own account.")
    return f"Lock {data['uid']}."


TEST_ACTIONS = {
    "realm": Action("realm", read=True, run=lambda c, d, x: c.call("env", ["realm"])["result"]),
    "lock": Action("lock", read=False, run=lock, effect=effect, input=SCHEMA),
}


def run(action: str, stdin: str = "", env: dict[str, str] | None = None,
        ipa: FakeIPA | None = None) -> tuple[dict[str, Any], int]:  # fmt: skip
    ipa = ipa or FakeIPA.sample()
    return execute(action, stdin, ENV if env is None else env, actions=TEST_ACTIONS,
                   transport=ipa.transport())  # fmt: skip


def test_a_read_action_answers_with_data() -> None:
    assert run("realm") == ({"format": 1, "data": {"realm": "IPA.EXAMPLE.ORG"}}, 0)


def test_ipa_error_becomes_an_error_envelope() -> None:
    envelope, code = run("lock", '{"uid": "ghost"}')
    assert envelope == {"format": 1, "error": "ghost: user not found"}
    assert code == 1


def test_preview_says_the_effect_and_changes_nothing() -> None:
    ipa = FakeIPA.sample()
    envelope, code = run("lock", '{"uid": "alice"}', {**ENV, "OPSTEND_PREVIEW": "1"}, ipa)
    assert (envelope, code) == ({"format": 1, "effect": "Lock alice."}, 0)
    assert ipa.calls == []
    assert ipa.logins == 0


def test_a_refusal_in_the_preview_is_an_error() -> None:
    envelope, code = run(
        "lock", '{"uid": "opstend-directory-panel"}', {**ENV, "OPSTEND_PREVIEW": "1"}
    )
    assert envelope == {"format": 1, "error": "Not the panel's own account."}
    assert code == 1


@pytest.mark.parametrize(
    ("stdin", "said"),
    [
        ("not json", "The input is not JSON."),
        ("[1]", "The input is not a JSON object."),
        ("{}", "uid is missing."),
        ('{"uid": "Alice"}', "uid does not have the expected form."),
        ('{"uid": "alice", "x": 1}', "x is not expected."),
        ('{"uid": 5}', "uid must be a text."),
    ],
)
def test_input_is_checked_before_anything_runs(stdin: str, said: str) -> None:
    ipa = FakeIPA.sample()
    envelope, code = run("lock", stdin, ipa=ipa)
    assert envelope == {"format": 1, "error": said}
    assert code == 1
    assert ipa.calls == []


def test_without_the_directory_it_says_what_is_missing() -> None:
    envelope, code = run("realm", env={k: v for k, v in ENV.items() if k != ENV_URL})
    assert code == 1
    assert "not connected" in envelope["error"]
    assert ENV_URL in envelope["error"]


def test_an_unknown_action_is_an_error() -> None:
    envelope, code = run("nothing")
    assert envelope == {"format": 1, "error": "There is no action nothing."}
    assert code == 2


def test_an_unexpected_failure_says_little() -> None:
    def broken(client: Client, data: dict[str, Any], ctx: Context) -> Any:
        raise RuntimeError(f"secret {PASSWORD}")

    actions = {"broken": Action("broken", read=True, run=broken)}
    envelope, code = execute("broken", "", ENV, actions=actions,
                             transport=FakeIPA.sample().transport())  # fmt: skip
    assert code == 1
    assert PASSWORD not in envelope["error"]
    assert "RuntimeError" in envelope["error"]


def test_main_prints_one_json_document(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in ENV:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr("sys.stdin.read", lambda: "")
    assert main(["status"]) == 1
    out = capsys.readouterr()
    assert json.loads(out.out)["format"] == 1
    assert out.err == ""
