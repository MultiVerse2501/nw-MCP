"""Tests for environment-based configuration."""

from __future__ import annotations

import pytest

from nw_mcp.config import (
    ALLOW_WRITE_ENV,
    INCLUDE_ARCHIVE_ENV,
    MAX_CHARS_ENV,
    PROJECT_PATH_ENV,
    Config,
    ConfigError,
)


def test_defaults_when_environ_empty():
    config = Config.from_environ({})
    assert config.project_path is None
    assert config.allow_write is False
    assert config.include_archive is False
    assert config.max_chars == 40_000


def test_valid_values(tmp_path):
    config = Config.from_environ(
        {
            PROJECT_PATH_ENV: str(tmp_path),
            ALLOW_WRITE_ENV: "1",
            INCLUDE_ARCHIVE_ENV: "true",
            MAX_CHARS_ENV: "1234",
        }
    )
    assert config.project_path == tmp_path
    assert config.allow_write is True
    assert config.include_archive is True
    assert config.max_chars == 1234


@pytest.mark.parametrize("raw", ["1", "true", "YES", "on"])
def test_bool_truthy_values(raw):
    assert Config.from_environ({ALLOW_WRITE_ENV: raw}).allow_write is True


@pytest.mark.parametrize("raw", ["0", "false", "no", "off", ""])
def test_bool_falsy_values(raw):
    assert Config.from_environ({ALLOW_WRITE_ENV: raw}).allow_write is False


def test_invalid_bool_raises():
    with pytest.raises(ConfigError, match="NW_MCP_ALLOW_WRITE"):
        Config.from_environ({ALLOW_WRITE_ENV: "maybe"})


def test_invalid_max_chars_raises():
    with pytest.raises(ConfigError, match="integer"):
        Config.from_environ({MAX_CHARS_ENV: "lots"})


def test_non_positive_max_chars_raises():
    with pytest.raises(ConfigError, match="positive"):
        Config.from_environ({MAX_CHARS_ENV: "0"})


def test_tilde_path_is_expanded():
    config = Config.from_environ({PROJECT_PATH_ENV: "~/my-novel.nw"})
    assert config.project_path is not None
    assert not str(config.project_path).startswith("~")


def test_blank_path_means_unconfigured():
    config = Config.from_environ({PROJECT_PATH_ENV: "   "})
    assert config.project_path is None
