from __future__ import annotations

import base64
import hashlib
import secrets


def generate_code_verifier() -> str:
    """Return an RFC 7636 verifier (43-128 unreserved characters)."""
    return secrets.token_urlsafe(64)[:96]


def generate_code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def generate_state() -> str:
    return secrets.token_urlsafe(32)

