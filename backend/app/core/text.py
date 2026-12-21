import re

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_SECRET_RES = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
    re.compile(r"(?i)(secret|token|password|api[_-]?key)\s*[:=]\s*\S+"),
]


def strip_control(value: str) -> str:
    return _CONTROL.sub("", value)


def clip(value: str, limit: int) -> str:
    value = strip_control(value).strip()
    return value if len(value) <= limit else value[: limit - 1] + "…"


def scrub_output(text: str) -> str:
    """Final scrub of assistant text: email addresses and secrets never leave the server."""
    text = EMAIL_RE.sub("[hidden]", text)
    for rx in _SECRET_RES:
        text = rx.sub("[hidden]", text)
    return text
