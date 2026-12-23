"""Remove identities and credentials from fetched text before it is saved.

Everything fetched from GitHub is untrusted data. It is only ever rewritten and stored.
"""

import re
from collections.abc import Iterable

# Organisations whose names are kept in github.com URLs. Every other owner is replaced, because
# an owner may be a person's username. Over-replacing is the safe direction.
_KEPT = (
    "actions apache astral-sh docker eslint microsoft nodejs numpy pandas-dev pnpm pypa python "
    "pytest-dev rolldown rollup rust-lang tokio-rs vitejs vitest-dev"
)
KEPT_OWNERS = frozenset(_KEPT.split())
_GENERIC_USERS = ("runner", "runneradmin", "Public", "Default", "<user>")
_GENERIC_NAMES = frozenset(("runner", "github", "root", "actions", "web-flow"))

_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private-key",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*-----|\Z)", re.S),
    ),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{16,}|github_pat_\w{20,})")),
    ("api-key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("aws-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("package-token", re.compile(r"\b(?:npm_[A-Za-z0-9]{30,}|pypi-AgE[\w-]{20,})")),
    ("jwt", re.compile(r"\beyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,}")),
    ("bearer", re.compile(r"(?i)\b(?:bearer|basic) +(?=[\w+/.=-]*\d)[\w+/.=-]{16,}")),
    ("url-credentials", re.compile(r"(?<=://)[^/\s:@'\"]+:[^/\s@'\"]+(?=@)")),
    ("signed-url", re.compile(r"(?i)(?<=[?&])(?:sig|signature|x-amz-[a-z-]+|token)=[^&\s'\"]+")),
    (
        "assigned-secret",
        re.compile(
            r"(?i)\b\w*(?:token|secret|password|passwd|api_?key)\w*[\"']?\s*[:=]\s*[\"']?"
            r"(?=[\w+/-]*\d)(?=[\w+/-]*[A-Za-z])[\w+/-]{16,}"
        ),
    ),
)

_EMAIL = re.compile(r"\b[\w.+-]+@(?:[\w-]+\.)+[A-Za-z]{2,}\b")
_TRAILER = re.compile(r"(?im)^.*\b(?:co-authored-by|signed-off-by|reviewed-by|reported-by):.*$\n?")
_HOME = re.compile(
    rf"(?P<root>/home/|/Users/|[A-Za-z]:(?:\\\\?|/)Users(?:\\\\?|/))"
    rf"(?!(?:{'|'.join(_GENERIC_USERS)})(?![\w.-]))[^/\\\s'\":<>]+"
)
_GITHUB_OWNER = re.compile(
    r"(?P<prefix>(?:(?<![\w.-])(?:www\.|gist\.)?github\.com[/:]|raw\.githubusercontent\.com/))"
    r"(?P<owner>[A-Za-z0-9][A-Za-z0-9-]*)"
)
# Paths on a phone or laptop, which name the app or employer of whoever pasted them.
_DEVICE_PATH = re.compile(r"file:///private/var/\S+")
# `@name`, but not `@scope/pkg`, `@pytest.mark`, `@decorator(` or `pkg@1.0`.
_MENTION = re.compile(r"(?<![\w/@.`-])@[A-Za-z0-9][A-Za-z0-9-]{0,38}(?![\w/(@-]|\.\w)")
_FENCE = re.compile(r"(```.*?(?:```|\Z))", re.S)


def find_secrets(text: str) -> list[str]:
    """Names of the credential or identity patterns still present in `text`."""
    found = [name for name, pattern in SECRET_PATTERNS if pattern.search(text)]
    if _EMAIL.search(text):
        found.append("email")
    return found


def _replace_names(text: str, names: Iterable[str]) -> str:
    wanted = {n.strip() for n in names}
    wanted = {n for n in wanted if len(n) > 2 and n.lower() not in _GENERIC_NAMES | KEPT_OWNERS}
    if not wanted:
        return text
    alternatives = "|".join(re.escape(n) for n in sorted(wanted, key=len, reverse=True))
    return re.sub(rf"(?i)(?<![A-Za-z0-9-])(?:{alternatives})(?![A-Za-z0-9-])", "<user>", text)


def _strip_mentions(text: str) -> str:
    parts = _FENCE.split(text)
    # Odd indexes are fenced code, where `@` is nearly always syntax.
    return "".join(p if i % 2 else _MENTION.sub("@<user>", p) for i, p in enumerate(parts))


def sanitize(text: str, names: Iterable[str] = (), *, prose: bool = False) -> str:
    """Return `text` without terminal codes, credentials, emails or usernames.

    `names` are the logins and author names the API reported for this item. `prose` also
    removes `@mentions`, which is right for issue text and wrong for logs.
    """
    text = _CONTROL.sub("", _ANSI.sub("", text.replace("\r\n", "\n")))
    for _, pattern in SECRET_PATTERNS:
        text = pattern.sub("<redacted>", text)
    text = _TRAILER.sub("", text)
    text = _EMAIL.sub("<email>", text)
    text = _DEVICE_PATH.sub("file://<local-path>", text)
    text = _HOME.sub(lambda m: m["root"] + "<user>", text)
    text = _GITHUB_OWNER.sub(
        lambda m: m[0] if m["owner"].lower() in KEPT_OWNERS else m["prefix"] + "<user>", text
    )
    text = _replace_names(text, names)
    return _strip_mentions(text) if prose else text
