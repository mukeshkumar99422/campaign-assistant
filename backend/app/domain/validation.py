"""Domain rules for campaign text: subject on one line, only the {{name}} placeholder."""
import re

from app.core.text import strip_control

_PLACEHOLDER = re.compile(r"\{\{(.*?)\}\}")


def sanitize_subject(value: str) -> str:
    return " ".join(strip_control(value).split())


def sanitize_message(value: str) -> str:
    return strip_control(value).strip()


def ensure_only_name_placeholder(value: str) -> str:
    for inner in _PLACEHOLDER.findall(value):
        if inner != "name":
            raise ValueError("only the {{name}} placeholder is allowed")
    return value
