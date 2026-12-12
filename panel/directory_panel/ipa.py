"""A small client of FreeIPA's JSON-RPC API.

Sign-in with user name and password at `<url>/session/login_password` gives the
`ipa_session` cookie; commands go to `<url>/session/json` as
`{"method": ..., "params": [args, options]}`. FreeIPA refuses requests whose Referer is
not below `https://<its host>/ipa`. A session that ended on the server answers 401;
then the client signs in once more and repeats the command, once.

The API version is pinned to that of FreeIPA 4.12.0 (2.254), which 4.12 and 4.13 accept
(a server answers an older client in that client's terms).
"""

from __future__ import annotations

import datetime
import ssl
from types import TracebackType
from typing import Any
from urllib.parse import urlsplit

import httpx

API_VERSION = "2.254"
TIMEOUT = 20.0

# Why FreeIPA refused a sign-in (`X-IPA-Rejection-Reason`), in plain words.
REJECTIONS = {
    "password-expired": (
        "The Directory says the password of this panel's account has expired. "
        "Let OpsTend give the panel a new key."
    ),
    "invalid-password": "The Directory refused the account {user}: wrong user name or password.",
    "user-locked": "The Directory has locked the account {user} of this panel.",
    "krbprincipal-expired": "The account {user} of this panel has expired in the Directory.",
    "denied": "The Directory refused the sign-in of {user}.",
}


class IpaError(Exception):
    """A refusal or failure, with a message for a person."""

    def __init__(self, message: str, *, name: str = "", code: int = 0) -> None:
        super().__init__(message)
        self.message = message
        self.name = name
        self.code = code


def user_from_dn(dn: str) -> str:
    """The user name of a bind DN `uid=<name>,cn=users,cn=accounts,<base>`."""
    first = dn.split(",", 1)[0].strip()
    key, _, value = first.partition("=")
    if key.strip().lower() != "uid" or not value.strip():
        raise IpaError(
            "The Directory account of this panel is not a FreeIPA user (uid=...). "
            "It needs the Directory with scope manage."
        )
    return value.strip()


def decode(value: Any) -> Any:
    """FreeIPA's JSON values as plain ones: DNS names and times as text."""
    if isinstance(value, list):
        return [decode(v) for v in value]
    if isinstance(value, dict):
        if set(value) == {"__dns_name__"}:
            return str(value["__dns_name__"])
        if set(value) == {"__datetime__"}:
            when = datetime.datetime.strptime(value["__datetime__"], "%Y%m%d%H%M%S%z")
            return when.astimezone(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        if set(value) == {"__base64__"}:
            return str(value["__base64__"])
        return {k: decode(v) for k, v in value.items()}
    return value


class Client:
    def __init__(
        self,
        url: str,
        ca_file: str | None,
        user: str,
        password: str,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = TIMEOUT,
    ) -> None:
        parts = urlsplit(url.strip())
        if parts.scheme != "https" or not parts.hostname or parts.path.rstrip("/") != "/ipa":
            raise IpaError(
                "This panel speaks FreeIPA's JSON-RPC at https://<directory>/ipa and needs the "
                "Directory with scope manage; it was given another address."
            )
        self.host = parts.hostname
        self.base = f"https://{parts.netloc}/ipa"
        self.user = user
        self._password = password
        verify: ssl.SSLContext | bool = (
            ssl.create_default_context(cafile=ca_file) if ca_file else True
        )
        self._http = httpx.Client(
            verify=verify,
            timeout=timeout,
            transport=transport,
            headers={"Referer": self.base},
        )
        self._signed_in = False

    def __enter__(self) -> Client:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def _post(self, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._http.post(f"{self.base}{path}", **kwargs)
        except httpx.HTTPError as exc:
            # The text of httpx's errors names the address and the reason, never the body.
            raise IpaError(f"The Directory at {self.host} cannot be reached: {exc}") from None

    def login(self) -> None:
        self._http.cookies.clear()
        response = self._post(
            "/session/login_password",
            data={"user": self.user, "password": self._password},
            headers={"Accept": "text/plain"},
        )
        if response.status_code == 200:
            self._signed_in = True
            return
        reason = response.headers.get("X-IPA-Rejection-Reason", "")
        if reason in REJECTIONS:
            raise IpaError(REJECTIONS[reason].format(user=self.user), name=reason)
        raise IpaError(f"The Directory refused the sign-in: HTTP {response.status_code}.")

    def _json(self, body: dict[str, Any]) -> httpx.Response:
        return self._post("/session/json", json=body, headers={"Accept": "application/json"})

    def call(
        self, method: str, args: list[Any] | None = None, options: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Run one command; its `result` object (with `result`, `count`, `truncated`...)."""
        body = {
            "method": method,
            "params": [list(args or []), {**(options or {}), "version": API_VERSION}],
            "id": 0,
        }
        if not self._signed_in:
            self.login()
        response = self._json(body)
        if response.status_code == 401:
            self.login()
            response = self._json(body)
            if response.status_code == 401:
                raise IpaError("The Directory ended the session again right after the sign-in.")
        if response.status_code != 200:
            raise IpaError(f"The Directory answered {method} with HTTP {response.status_code}.")
        try:
            answer = response.json()
        except ValueError:
            raise IpaError(f"The Directory did not answer {method} with JSON.") from None
        error = answer.get("error")
        if error:
            raise IpaError(
                str(error.get("message") or error.get("name") or "unknown error"),
                name=str(error.get("name") or ""),
                code=int(error.get("code") or 0),
            )
        result = decode(answer.get("result"))
        if not isinstance(result, dict):
            raise IpaError(f"The Directory answered {method} with something unexpected.")
        return result

    def batch(
        self, calls: list[tuple[str, list[Any], dict[str, Any]]], keeponly: list[str] | None = None
    ) -> list[dict[str, Any]]:
        """Several commands in one request (`batch`). Each answer is the command's result
        object, or `{"error": message, "error_name": ...}` for one that failed."""
        methods = [{"method": m, "params": [a, o]} for m, a, o in calls]
        options: dict[str, Any] = {"keeponly": keeponly} if keeponly else {}
        results = self.call("batch", methods, options).get("results") or []
        return [r if isinstance(r, dict) else {"error": "no answer"} for r in results]
