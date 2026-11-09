"""Шифрование refresh-токена Google Диска (Fernet, ключ из SECRET_KEY)."""
import pytest

from homework import crypto

TOKEN = "1//0g-fake-refresh-token-for-tests"


def test_roundtrip():
    enc = crypto.encrypt(TOKEN)
    assert enc != TOKEN
    assert TOKEN not in enc
    assert crypto.decrypt(enc) == TOKEN


def test_other_secret_key_cannot_decrypt(settings):
    enc = crypto.encrypt(TOKEN)
    settings.SECRET_KEY = "another-secret-key-for-test"
    with pytest.raises(crypto.DecryptError):
        crypto.decrypt(enc)
