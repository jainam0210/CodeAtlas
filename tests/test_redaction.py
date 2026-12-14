"""SPEC §11.2: high-confidence secrets are masked before text leaves the machine."""

from __future__ import annotations

import pytest

from codeatlas.ai.redaction import MASK, redact

# Fake values with the real formats; none of them is a live credential.
CASES = [
    "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEAfakefakefake\n-----END RSA PRIVATE KEY-----",
    "aws_access_key_id = AKIAABCDEFGHIJKLMNOP",
    'aws_secret_access_key = "abcdEFGHijklMNOPqrstUVWXyz0123456789ABCD"',
    '{"type": "service_account", "private_key": "-----BEGIN KEY-----abcdefghijklmnopqrstuvwxyz"}',
    "GOOGLE = 'AIzaSyA-fake_fake_fake_fake_fake_fake12'",
    "token: ghp_abcdefghijklmnopqrstuvwxyzABCDEFGHIJ",
    "SLACK = xoxb-123456789012-abcdefghijkl",
    "stripe = sk_live_abcdefghijklmnop1234",
    'password = "hunter22hunter"',
    "API_KEY: 'k-1234567890'",
    'db_secret := "s3cr3t-value"',
]
SECRETS = [
    "MIIEowIBAAKCAQEAfakefakefake",
    "AKIAABCDEFGHIJKLMNOP",
    "abcdEFGHijklMNOPqrstUVWXyz0123456789ABCD",
    "abcdefghijklmnopqrstuvwxyz",
    "AIzaSyA-fake_fake_fake_fake_fake_fake12",
    "ghp_abcdefghijklmnopqrstuvwxyzABCDEFGHIJ",
    "xoxb-123456789012-abcdefghijkl",
    "sk_live_abcdefghijklmnop1234",
    "hunter22hunter",
    "k-1234567890",
    "s3cr3t-value",
]


@pytest.mark.parametrize(("text", "secret"), list(zip(CASES, SECRETS, strict=True)))
def test_secret_formats_are_masked(text: str, secret: str) -> None:
    masked, count = redact(text)
    assert secret not in masked
    assert MASK in masked
    assert count >= 1


def test_ordinary_code_is_untouched() -> None:
    code = 'def token_count(text):\n    password_field = form["password"]\n    return len(text)\n'
    assert redact(code) == (code, 0)


def test_assignment_keeps_the_name() -> None:
    masked, _ = redact('API_TOKEN = "abcd1234efgh"')
    assert masked == f'API_TOKEN = "{MASK}"'
