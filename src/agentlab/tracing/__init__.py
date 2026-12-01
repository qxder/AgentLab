"""Sanitize observable data before it reaches storage or an export."""
import os
import re
from pathlib import Path

from dotenv import dotenv_values

SENSITIVE = r"(?:api[_ -]?key|authorization|password|client[_ -]?secret|access[_ -]?token|refresh[_ -]?token|secret)"
NAMED_VALUE = re.compile(
    r'(?i)(\b(?:[\w-]+[_-])?' + SENSITIVE
    + r'["\']?\s*[:=]\s*)(?:"[^"]*"|\'[^\']*\'|(?:bearer\s+)?[^\s&,;}]+)'
)
BEARER = re.compile(r"(?i)\bbearer\s+[\w./+=~-]+")
KEY_PREFIX = re.compile(r"\bsk-[\w-]{8,}\b")
SENSITIVE_KEY = re.compile(r"(?i)(?:^|[_-])" + SENSITIVE + r"$")
ENV_KEYS = ("AGENTLAB_OPENAI_API_KEY", "AGENTLAB_LOCAL_API_KEY", "OPENAI_API_KEY")
MASK = "[REDACTED]"


class Redactor:
    def __init__(self, secrets: tuple[str, ...] = ()):
        config = {**dotenv_values(Path.cwd() / ".env", interpolate=False), **os.environ}
        values = {*secrets, *(config.get(key) for key in ENV_KEYS)}
        self.secrets = sorted(filter(None, values), key=len, reverse=True)

    def clean(self, value):
        if isinstance(value, str):
            return self._text(value)
        if isinstance(value, dict):
            return {
                self._text(key, is_key=True): MASK if SENSITIVE_KEY.search(key) else self.clean(item)
                for key, item in value.items()
            }
        if isinstance(value, (list, tuple)):
            return [self.clean(item) for item in value]
        return value

    def _text(self, value: str, *, is_key: bool = False) -> str:
        value = NAMED_VALUE.sub(r"\1" + MASK, value)
        for secret in self.secrets:
            if len(secret) >= 6:
                value = value.replace(secret, MASK)
            elif not is_key:
                value = re.sub(r"(?<!\w)" + re.escape(secret) + r"(?!\w)", MASK, value)
        return KEY_PREFIX.sub(MASK, BEARER.sub(MASK, value))
