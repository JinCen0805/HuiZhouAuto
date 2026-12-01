"""环境配置文件（HP_ENV_FILE）：一个文件装一个环境，切换只改这一个变量。"""
from __future__ import annotations

from core.config import Config
from core.env_profile import accounts_file, environment


def _profile(tmp_path, monkeypatch, text: str):
    path = tmp_path / ".env.demo"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setenv("HP_ENV_FILE", str(path))
    return path


def test_profile_provides_env_and_base_url(tmp_path, monkeypatch):
    _profile(tmp_path, monkeypatch,
             "HP_ENV=online\nHP_BASE_URL=http://127.0.0.1:9\n")
    cfg = Config.load()
    assert cfg.environment == "online"
    assert cfg.base_url == "http://127.0.0.1:9"


def test_profile_provides_password(tmp_path, monkeypatch):
    _profile(tmp_path, monkeypatch, "HP_PASSWORD_CBBM1=secret-from-profile\n")
    assert Config.load().password("cbbm1") == "secret-from-profile"


def test_profile_provides_accounts_file(tmp_path, monkeypatch):
    acc = tmp_path / "accounts.demo.json"
    _profile(tmp_path, monkeypatch, f"HP_ACCOUNTS_FILE={acc}\n")
    assert accounts_file() == acc


def test_process_env_wins_over_profile(tmp_path, monkeypatch):
    _profile(tmp_path, monkeypatch, "HP_ENV=online\nHP_BASE_URL=http://127.0.0.1:9\n")
    monkeypatch.setenv("HP_BASE_URL", "http://127.0.0.1:8")
    assert Config.load().base_url == "http://127.0.0.1:8"


def test_missing_profile_falls_back_to_local(tmp_path, monkeypatch):
    monkeypatch.setenv("HP_ENV_FILE", str(tmp_path / "not-exist.env"))
    cfg = Config.load()
    assert cfg.environment == "local"
    assert environment() == "local"


def test_profile_with_bom_is_readable(tmp_path, monkeypatch):
    """记事本/PowerShell 写出的 .env 带 BOM 时，第一行的键不能变成 \\ufeffHP_ENV。"""
    path = tmp_path / ".env.bom"
    path.write_text("HP_ENV=online\nHP_PASSWORD_CBBM1=secret\n", encoding="utf-8-sig")
    monkeypatch.setenv("HP_ENV_FILE", str(path))
    cfg = Config.load()
    assert cfg.environment == "online"
    assert cfg.password("cbbm1") == "secret"
