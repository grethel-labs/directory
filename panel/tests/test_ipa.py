"""The JSON-RPC client: sign-in, one new sign-in when the session ended, FreeIPA errors."""

from __future__ import annotations

import httpx
import pytest

from directory_panel.ipa import API_VERSION, Client, IpaError, decode, user_from_dn
from fake_ipa import PANEL_USER, PASSWORD, URL, FakeIPA


def client(ipa: FakeIPA, password: str = PASSWORD) -> Client:
    return Client(URL, None, PANEL_USER, password, transport=ipa.transport())


def test_login_then_call() -> None:
    ipa = FakeIPA.sample()
    with client(ipa) as c:
        answer = c.call("ping")
        assert answer["summary"].startswith("IPA server version 4.12.2")
        c.call("ping")
    assert ipa.logins == 1
    assert [name for name, _, _ in ipa.calls] == ["ping", "ping"]
    assert API_VERSION == "2.254"


def test_relogin_once_on_expiry() -> None:
    ipa = FakeIPA.sample()
    with client(ipa) as c:
        c.call("ping")
        ipa.expire = 1
        assert c.call("env", ["realm"])["result"] == {"realm": "IPA.EXAMPLE.ORG"}
    assert ipa.logins == 2


def test_an_expiry_right_after_the_new_sign_in_is_an_error() -> None:
    ipa = FakeIPA.sample()
    with client(ipa) as c:
        c.call("ping")
        ipa.expire = 2
        with pytest.raises(IpaError, match="ended the session again"):
            c.call("ping")
    assert ipa.logins == 2


def test_freeipa_errors_carry_its_message() -> None:
    ipa = FakeIPA.sample()
    with client(ipa) as c, pytest.raises(IpaError) as caught:
        c.call("user_disable", ["ghost"])
    assert caught.value.message == "ghost: user not found"
    assert caught.value.name == "NotFound"
    assert caught.value.code == 4001


@pytest.mark.parametrize(
    ("expired", "password", "said"),
    [
        (True, PASSWORD, "password of this panel's account has expired"),
        (False, "not-the-password-4711", "refused the account opstend-directory-panel"),
    ],
)
def test_a_refused_sign_in_says_why_and_never_the_password(
    expired: bool, password: str, said: str
) -> None:
    ipa = FakeIPA.sample()
    ipa.password_expired = expired
    with client(ipa, password) as c, pytest.raises(IpaError) as caught:
        c.call("ping")
    assert said in caught.value.message
    assert password not in caught.value.message


def test_an_unreachable_directory_is_an_error() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    c = Client(URL, None, PANEL_USER, PASSWORD, transport=httpx.MockTransport(down))
    with pytest.raises(IpaError, match="cannot be reached"):
        c.call("ping")


@pytest.mark.parametrize("url", ["ldaps://ipa.example.org:636", "http://ipa.example.org/ipa"])
def test_only_the_https_json_rpc_address_is_taken(url: str) -> None:
    with pytest.raises(IpaError, match="scope manage"):
        Client(url, None, PANEL_USER, PASSWORD)


def test_values_of_freeipa_are_decoded() -> None:
    assert decode({"a": [{"__dns_name__": "www"}], "b": {"__datetime__": "20460501120000Z"}}) == {
        "a": ["www"],
        "b": "2046-05-01T12:00:00Z",
    }


def test_the_user_comes_from_the_bind_dn() -> None:
    dn = "uid=opstend-x,cn=users,cn=accounts,dc=ipa,dc=example,dc=org"
    assert user_from_dn(dn) == "opstend-x"
    with pytest.raises(IpaError):
        user_from_dn("cn=opstend-x,cn=sysaccounts,cn=etc,dc=ipa,dc=example,dc=org")
