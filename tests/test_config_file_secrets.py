"""Tests for the ``*_FILE`` secret source of ``WorkerConfig``.

The production overlay of ``media-service-m8`` (``hardened_media_m8``) mounts
four Docker secrets into the worker and names them through ``*_FILE``
variables. These tests pin that the worker reads each of them, that a file
outranks a plaintext value, and that a missing file fails closed.
"""

from pathlib import Path

import pytest
from pydantic import SecretStr

from worker.config import (
    PLACEHOLDER_SECRET,
    WorkerConfig,
    _build_file_secret_source,
    _read_secret_file,
)

#: The four secrets the production overlay gives ``media_worker``, with a
#: distinct value each (the token must not equal the Redis or S3 secret).
OVERLAY_SECRETS = {
    "MEDIA_INTERNAL_SERVICE_TOKEN": "FileService!Token1secure",
    "MEDIA_REDIS_PASSWORD": "FileRedis!Pass1secure",
    "S3_ACCESS_KEY": "file-media-rw",
    "S3_SECRET_KEY": "FileS3!Secret1secure",
}


def _plain(config: WorkerConfig, field: str) -> str:
    value = getattr(config, field)
    return value.get_secret_value() if isinstance(value, SecretStr) else value


def _mount(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, field: str, content: str
) -> Path:
    """Write ``content`` as a secret file and point ``<field>_FILE`` at it."""
    path = tmp_path / field.lower()
    path.write_text(content + "\n", encoding="utf-8")
    monkeypatch.setenv(f"{field}_FILE", str(path))
    return path


# ── _read_secret_file ─────────────────────────────────────────────────────────


def test_read_secret_file_returns_stripped_contents(tmp_path):
    path = tmp_path / "token"
    path.write_text("  s3cret-value\n", encoding="utf-8")
    assert _read_secret_file(str(path), "S3_SECRET_KEY") == "s3cret-value"


def test_read_secret_file_missing_names_the_field(tmp_path):
    with pytest.raises(ValueError, match="S3_SECRET_KEY_FILE points to a missing"):
        _read_secret_file(str(tmp_path / "absent"), "S3_SECRET_KEY")


def test_read_secret_file_rejects_a_directory(tmp_path):
    with pytest.raises(ValueError, match="points to a missing file"):
        _read_secret_file(str(tmp_path), "S3_SECRET_KEY")


# ── _build_file_secret_source ─────────────────────────────────────────────────


def test_source_empty_without_file_variables(monkeypatch):
    for field in OVERLAY_SECRETS:
        monkeypatch.delenv(f"{field}_FILE", raising=False)
    assert _build_file_secret_source(WorkerConfig)() == {}


def test_source_ignores_a_file_variable_for_no_field(monkeypatch, tmp_path):
    _mount(monkeypatch, tmp_path, "NOT_A_WORKER_FIELD", "nope")
    assert "NOT_A_WORKER_FIELD" not in _build_file_secret_source(WorkerConfig)()


def test_source_ignores_an_empty_file_variable(monkeypatch):
    monkeypatch.setenv("S3_SECRET_KEY_FILE", "")
    assert "S3_SECRET_KEY" not in _build_file_secret_source(WorkerConfig)()


# ── WorkerConfig reads the overlay's secrets ──────────────────────────────────


@pytest.mark.parametrize("field", sorted(OVERLAY_SECRETS))
def test_each_overlay_secret_is_read_from_its_file(monkeypatch, tmp_path, field):
    """``<FIELD>_FILE`` sets the field, and outranks a plaintext env value."""
    monkeypatch.setenv(field, "Plain!EnvValue1other")
    _mount(monkeypatch, tmp_path, field, OVERLAY_SECRETS[field])
    assert _plain(WorkerConfig(), field) == OVERLAY_SECRETS[field]


def test_all_four_overlay_secrets_together(monkeypatch, tmp_path):
    for field, value in OVERLAY_SECRETS.items():
        _mount(monkeypatch, tmp_path, field, value)
    config = WorkerConfig()
    for field, value in OVERLAY_SECRETS.items():
        assert _plain(config, field) == value
    assert config.service_token == OVERLAY_SECRETS["MEDIA_INTERNAL_SERVICE_TOKEN"]
    assert config.redis_password == OVERLAY_SECRETS["MEDIA_REDIS_PASSWORD"]
    storage = config.storage_config()
    assert storage.access_key == OVERLAY_SECRETS["S3_ACCESS_KEY"]
    assert storage.secret_key == OVERLAY_SECRETS["S3_SECRET_KEY"]


# ── Override order: init kwargs > *_FILE > env > .env ─────────────────────────


def test_init_kwargs_outrank_a_secret_file(monkeypatch, tmp_path):
    _mount(monkeypatch, tmp_path, "S3_ACCESS_KEY", "from-file")
    assert WorkerConfig(S3_ACCESS_KEY="from-init").S3_ACCESS_KEY == "from-init"


def test_secret_file_outranks_the_dotenv_file(monkeypatch, tmp_path):
    monkeypatch.delenv("S3_ACCESS_KEY", raising=False)
    dotenv = tmp_path / ".env"
    dotenv.write_text("S3_ACCESS_KEY=from-dotenv\n", encoding="utf-8")
    assert WorkerConfig(_env_file=dotenv).S3_ACCESS_KEY == "from-dotenv"

    _mount(monkeypatch, tmp_path, "S3_ACCESS_KEY", "from-file")
    assert WorkerConfig(_env_file=dotenv).S3_ACCESS_KEY == "from-file"


def test_env_still_outranks_the_dotenv_file(monkeypatch, tmp_path):
    """The fix inserts the file source only; env > .env is unchanged."""
    dotenv = tmp_path / ".env"
    dotenv.write_text("S3_ACCESS_KEY=from-dotenv\n", encoding="utf-8")
    monkeypatch.setenv("S3_ACCESS_KEY", "from-env")
    assert WorkerConfig(_env_file=dotenv).S3_ACCESS_KEY == "from-env"


# ── Fail closed ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("field", sorted(OVERLAY_SECRETS))
def test_missing_secret_file_fails_construction(monkeypatch, tmp_path, field):
    monkeypatch.setenv(f"{field}_FILE", str(tmp_path / "absent"))
    with pytest.raises(ValueError, match=f"{field}_FILE points to a missing file"):
        WorkerConfig()


def test_production_boots_on_the_overlay_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("ENVIRONMENT", "production")
    for field, value in OVERLAY_SECRETS.items():
        monkeypatch.setenv(field, PLACEHOLDER_SECRET)
        _mount(monkeypatch, tmp_path, field, value)
    config = WorkerConfig()
    assert config.is_production
    assert config.service_token == OVERLAY_SECRETS["MEDIA_INTERNAL_SERVICE_TOKEN"]


@pytest.mark.parametrize("field", sorted(OVERLAY_SECRETS))
def test_production_refuses_a_placeholder_secret_file(monkeypatch, tmp_path, field):
    monkeypatch.setenv("ENVIRONMENT", "production")
    for name, value in OVERLAY_SECRETS.items():
        _mount(monkeypatch, tmp_path, name, value)
    _mount(monkeypatch, tmp_path, field, PLACEHOLDER_SECRET)
    with pytest.raises(ValueError, match=f"placeholder credentials: .*{field}"):
        WorkerConfig()


@pytest.mark.parametrize("field", sorted(OVERLAY_SECRETS))
def test_production_refuses_a_missing_secret_file(monkeypatch, tmp_path, field):
    monkeypatch.setenv("ENVIRONMENT", "production")
    for name, value in OVERLAY_SECRETS.items():
        _mount(monkeypatch, tmp_path, name, value)
    monkeypatch.setenv(f"{field}_FILE", str(tmp_path / "absent"))
    with pytest.raises(ValueError, match=f"{field}_FILE points to a missing file"):
        WorkerConfig()


# ── Errors never echo configuration values ────────────────────────────────────


def test_production_refusal_error_does_not_echo_secret_values(monkeypatch, tmp_path):
    """The refusal names the unsafe field but never prints any secret value.

    Pydantic's default error text appends ``input_value=`` with the model's raw
    input, which here holds every secret read from env or a ``*_FILE`` mount.
    """
    monkeypatch.setenv("ENVIRONMENT", "production")
    for name, value in OVERLAY_SECRETS.items():
        _mount(monkeypatch, tmp_path, name, value)
    _mount(monkeypatch, tmp_path, "S3_SECRET_KEY", PLACEHOLDER_SECRET)
    with pytest.raises(ValueError) as excinfo:
        WorkerConfig()
    message = str(excinfo.value)
    assert "S3_SECRET_KEY" in message
    assert "input_value" not in message
    for field in (
        "MEDIA_INTERNAL_SERVICE_TOKEN",
        "MEDIA_REDIS_PASSWORD",
        "S3_ACCESS_KEY",
    ):
        assert OVERLAY_SECRETS[field] not in message


def test_field_validation_error_does_not_echo_the_input(monkeypatch):
    """A rejected value is not repeated in the error (it may be a secret)."""
    monkeypatch.setenv("MEDIA_REDIS_PORT", "Secret!LikeValue1")
    with pytest.raises(ValueError) as excinfo:
        WorkerConfig()
    message = str(excinfo.value)
    assert "MEDIA_REDIS_PORT" in message
    assert "Secret!LikeValue1" not in message
