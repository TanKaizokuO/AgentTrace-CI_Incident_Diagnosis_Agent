"""A read-only GitHub API client. It can only send GET requests."""

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Protocol

API = "https://api.github.com"
# Stop well before the limit: other work shares this account.
MIN_REMAINING = 200


class GitHubError(Exception):
    """A request failed."""


class RateLimitError(GitHubError):
    """The rate limit is used up or nearly so. Rerun later; collection resumes."""


class Reader(Protocol):
    def get_json(self, path: str, params: dict[str, str] | None = None) -> Any: ...

    def get_text(self, path: str) -> str: ...


def build_request(url: str, token: str) -> urllib.request.Request:
    if not url.startswith(API + "/"):
        raise GitHubError("only the GitHub API may be requested")
    request = urllib.request.Request(  # noqa: S310 - the scheme and host are checked above
        url,
        method="GET",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "dataset-collector"},
    )
    # Job logs redirect to another host, which must never receive the token.
    request.add_unredirected_header("Authorization", f"Bearer {token}")
    return request


class GitHubReader:
    def __init__(self, token: str) -> None:
        self._token = token

    def _get(self, path: str, params: dict[str, str] | None = None) -> bytes:
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        request = build_request(f"{API}/{path}{query}", self._token)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                remaining = response.headers.get("x-ratelimit-remaining")
                resource = response.headers.get("x-ratelimit-resource")
                body: bytes = response.read()
        except urllib.error.HTTPError as error:
            limited = error.code == 429 or (
                error.code == 403
                and (
                    error.headers.get("x-ratelimit-remaining") == "0"
                    or error.headers.get("retry-after") is not None
                )
            )
            kind = RateLimitError if limited else GitHubError
            raise kind(f"GET {path}: HTTP {error.code}") from None
        except (urllib.error.URLError, TimeoutError) as error:
            raise GitHubError(f"GET {path}: {type(error).__name__}") from None
        if resource == "core" and remaining is not None and int(remaining) < MIN_REMAINING:
            raise RateLimitError(f"only {remaining} requests left")
        return body

    def get_json(self, path: str, params: dict[str, str] | None = None) -> Any:
        return json.loads(self._get(path, params))

    def get_text(self, path: str) -> str:
        return self._get(path).decode("utf-8", errors="replace")
