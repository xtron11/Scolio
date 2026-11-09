"""Ремонт F1: боевой режим без SECRET_KEY и режим транзакций SQLite."""
import runpy
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured

SETTINGS = Path(__file__).resolve().parent.parent / "config" / "settings.py"


def _load(monkeypatch, **env):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return runpy.run_path(str(SETTINGS))


def test_production_without_secret_key_fails_at_start(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        _load(monkeypatch, DEBUG="False", SECRET_KEY="")


def test_production_with_secret_key_starts(monkeypatch):
    ns = _load(monkeypatch, DEBUG="False", SECRET_KEY="x" * 50)
    assert ns["SECRET_KEY"] == "x" * 50


def test_debug_without_secret_key_uses_dev_key(monkeypatch):
    ns = _load(monkeypatch, DEBUG="True", SECRET_KEY="")
    assert ns["SECRET_KEY"]


def test_sqlite_uses_immediate_transactions(monkeypatch, tmp_path):
    ns = _load(monkeypatch, DATABASE_URL=f"sqlite:///{(tmp_path / 'x.sqlite3').as_posix()}")
    assert ns["DATABASES"]["default"]["OPTIONS"]["transaction_mode"] == "IMMEDIATE"


def test_postgres_has_no_sqlite_transaction_mode(monkeypatch):
    ns = _load(monkeypatch, DATABASE_URL="postgres://u:p@localhost:5432/scolio")
    assert "transaction_mode" not in ns["DATABASES"]["default"].get("OPTIONS", {})
