"""Secure storage for the Canvas access token using the OS credential store.

On Windows this uses Windows Credential Manager (via the `keyring` package),
so the token is never written to disk in plain text and never lives in the
SQLite database or source code.
"""

import keyring

from config import KEYRING_SERVICE, KEYRING_USERNAME


def save_token(token: str) -> None:
    keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, token)


def get_token() -> str | None:
    return keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)


def delete_token() -> None:
    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except keyring.errors.PasswordDeleteError:
        pass


def has_token() -> bool:
    return bool(get_token())
