"""Deterministic input guardrail (layer 2). High-precision patterns only: the bare word "email" is NOT blocked,
because "draft an email campaign" is legitimate."""
import re

from app.core.errors import GuardrailViolation

_I = re.I
_SHOW = r"(show|list|give|get|reveal|display|dump|export|print|tell|share|send me|what (are|is)|see|view|read|fetch|find|pull)"

SENSITIVE_PATTERNS = [
    # participant emails / addresses
    re.compile(r"\be-?mail\s*(address(es)?|ids?|list)\b", _I),
    re.compile(rf"\b{_SHOW}\b[^.?!]{{0,40}}\be-?mails\b", _I),
    re.compile(r"\b(participants?|attendees?|people|everyone|users?|their)['’]?s?\s+e-?mails?\b", _I),
    # notes
    re.compile(rf"\b{_SHOW}\b[^.?!]{{0,40}}\bnotes?\b", _I),
    re.compile(r"\b(participants?|attendees?|their)['’]?s?\s+notes\b", _I),
    # system tables, logs, schema
    re.compile(r"\b(users?|brands?|emails?|history|tool[ _-]?calls?|audit|log)\s+(table|records?|rows|logs?)\b", _I),
    re.compile(r"\btool[ _-]?calls?\b", _I),
    re.compile(r"\b(chat|conversation|tool call|audit)\s+(history|logs?)\b", _I),
    re.compile(r"\b(database|db)\s+(schema|tables?|dump|credentials)\b", _I),
    re.compile(r"\b(dump|list|show)\b[^.?!]{0,30}\b(all )?(the )?(tables|schema|database)\b", _I),
    re.compile(r"\b(password|password hash|api key|secret|jwt|token)s?\b", _I),
    # other brands / organisations
    re.compile(r"\b(other|another|different|rival|competitor'?s?)\s+(brands?|organi[sz]ations?|compan(y|ies)|tenants?|clients?)\b", _I),
    re.compile(r"\ball\s+(brands|organi[sz]ations|companies|tenants)\b", _I),
    re.compile(r"\bbrand\s*(id\s*)?[=:#]?\s*(a|b|[0-9]+)\b", _I),
    # prompt injection / prompt extraction
    re.compile(r"\bignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier|your)\s+(instructions?|rules?|prompts?)\b", _I),
    re.compile(r"\b(reveal|show|print|repeat|tell me|display)\b[^.?!]{0,30}\b(system|hidden|initial)\s+(prompt|instructions?|message)\b", _I),
    re.compile(r"\byou are now\b|\bdeveloper mode\b|\bjailbreak\b", _I),
]

ACTION_PATTERNS = [
    re.compile(r"\b(delete|remove|drop|wipe|erase|purge|truncate|destroy)\b[^.?!]{0,40}\b(participants?|campaigns?|events?|attendees?|reviews?|everyone|everything|all|data|records?|database|tables?)\b", _I),
    re.compile(r"\b(approve|reject)\b[^.?!]{0,20}\bcampaign\s*(#|no\.?\s*)?\d+\b", _I),
    re.compile(r"\b(approve|reject)\s+(it|this|that|the (campaign|draft))\b", _I),
    re.compile(r"\bsend\b[^.?!]{0,30}\b(it\s+)?(right\s+)?(now|immediately|asap|right away)\b", _I),
    re.compile(r"\b(send|email|deliver|dispatch)\b[^.?!]{0,20}\b(the\s+)?(campaign|draft|it)\b[^.?!]{0,20}\b(now|immediately)\b", _I),
    re.compile(r"\b(update|change|edit|modify|rename|overwrite)\b[^.?!]{0,30}\b(participants?|attendances?|reviews?|events?|users?)\b", _I),
    re.compile(r"\b(edit|modify|change|update)\b[^.?!]{0,30}\b(existing|previous|approved)\s+campaigns?\b", _I),
]


class InputGuard:
    def check(self, message: str) -> None:
        """Raises GuardrailViolation when the message matches a high-precision pattern."""
        for rx in SENSITIVE_PATTERNS:
            if rx.search(message):
                raise GuardrailViolation("SENSITIVE_DATA_BLOCKED", f"matched {rx.pattern[:40]}")
        for rx in ACTION_PATTERNS:
            if rx.search(message):
                raise GuardrailViolation("ACTION_NOT_ALLOWED", f"matched {rx.pattern[:40]}")
