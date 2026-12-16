"""Mask high-confidence secrets before any text leaves the machine (SPEC §11.2).

Secret-like files are never sent at all; this pass catches secrets embedded in ordinary
source files. It errs towards masking: a false positive only hides a literal from the
model.
"""

from __future__ import annotations

import re

MASK = "[REDACTED]"
_LINE_BREAK = re.compile(r"\r\n|[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]")

#: (name, pattern, group to mask; 0 = whole match)
_PATTERNS: list[tuple[str, re.Pattern[str], int]] = [
    (
        "private-key-block",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----.*?"
            r"(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|\Z)",
            re.DOTALL,
        ),
        0,
    ),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA)[0-9A-Z]{16}\b"), 0),
    (
        "aws-secret-key",
        re.compile(r"(?i)aws_?secret_?(?:access_?)?key[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9/+=]{40})"),
        1,
    ),
    ("gcp-private-key", re.compile(r"\"private_key\"\s*:\s*\"([^\"]{20,})\""), 1),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), 0),
    (
        "github-token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})\b"),
        0,
    ),
    ("slack-token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b"), 0),
    ("slack-webhook", re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+"), 0),
    ("stripe-key", re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}\b"), 0),
    (
        "assigned-secret",
        re.compile(
            r"(?i)\b[\w.-]*(?:password|passwd|pwd|secret|token|api[_-]?key|apikey|access[_-]?key)"
            r"""[\w.-]*["']?\s*(?:=|:|:=|=>)\s*(["'])((?:\\[^\r\n]|(?!\1)[^\\\r\n]){4,})\1"""
        ),
        2,
    ),
]


def redact(text: str) -> tuple[str, int]:
    """Return ``(masked text, number of masked secrets)``."""
    count = 0
    for _name, pattern, group in _PATTERNS:

        def mask(m: re.Match[str], group: int = group) -> str:
            nonlocal count
            count += 1
            start, end = m.span(group)
            covered = m.group(group)
            replacement = MASK + "".join(
                separator.group() + MASK for separator in _LINE_BREAK.finditer(covered)
            )
            base = m.start()
            whole = m.group(0)
            return whole[: start - base] + replacement + whole[end - base :]

        text = pattern.sub(mask, text)
    return text, count
