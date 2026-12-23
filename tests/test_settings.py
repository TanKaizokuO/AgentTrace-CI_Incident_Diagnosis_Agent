from pathlib import Path

import pytest

from agenttrace.settings import Settings


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for name in Settings.model_fields:
        monkeypatch.delenv(f"AGENTTRACE_{name.upper()}", raising=False)


def test_environment_overrides_dotenv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("AGENTTRACE_REDIS_URL=redis://from-file\nAGENTTRACE_DB_PORT=1\n")
    assert Settings().redis_url == "redis://from-file"

    monkeypatch.setenv("AGENTTRACE_REDIS_URL", "redis://from-env")
    assert Settings().redis_url == "redis://from-env"


def test_secret_key_is_not_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTTRACE_LANGFUSE_SECRET_KEY", "sk-lf-do-not-print")
    settings = Settings()

    assert "sk-lf-do-not-print" not in repr(settings)
    assert settings.langfuse_secret_key is not None
    assert settings.langfuse_secret_key.get_secret_value() == "sk-lf-do-not-print"
