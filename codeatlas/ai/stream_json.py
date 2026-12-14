"""Stream the decoded ``answer_markdown`` value out of a JSON object as it is generated
(SPEC §11.4 step 5: answer text streams, the validated payload follows)."""

from __future__ import annotations

import json
import re

_KEY = re.compile(r'"answer_markdown"\s*:\s*"')
_PARTIAL_UNICODE = re.compile(r"\\u[0-9a-fA-F]{0,3}$")
_HIGH_SURROGATE = re.compile(r"\\u[dD][89abAB][0-9a-fA-F]{2}$")


class AnswerTextExtractor:
    """Feed raw model text; get back only the newly decoded answer characters."""

    def __init__(self) -> None:
        self._buf = ""
        self._start: int | None = None
        self._emitted = 0
        self.done = False

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        if self.done:
            return ""
        if self._start is None:
            m = _KEY.search(self._buf)
            if m is None:
                return ""
            self._start = m.end()
        raw = self._buf[self._start :]
        end = _closing_quote(raw)
        if end is not None:
            raw = raw[:end]
            self.done = True
        else:
            raw = _safe_prefix(raw)
        try:
            text = json.loads(f'"{raw}"')
        except json.JSONDecodeError:
            return ""
        new = text[self._emitted :]
        self._emitted = len(text)
        return str(new)

    @property
    def raw(self) -> str:
        return self._buf


def _closing_quote(raw: str) -> int | None:
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\":
            i += 2
            continue
        if ch == '"':
            return i
        i += 1
    return None


def _safe_prefix(raw: str) -> str:
    """Drop a trailing incomplete escape sequence so the prefix decodes."""
    trailing = len(raw) - len(raw.rstrip("\\"))
    if trailing % 2 == 1:
        raw = raw[:-1]
    raw = _PARTIAL_UNICODE.sub("", raw)
    return _HIGH_SURROGATE.sub("", raw)
