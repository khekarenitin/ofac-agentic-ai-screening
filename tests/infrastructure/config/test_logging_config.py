
from unittest.mock import patch

from app.infrastructure.config import logging_config


def test_configure_logging_creates_log_directory(tmp_path):
    log_dir = tmp_path / "logs"

    with (
        patch.object(logging_config, "LOG_DIR", log_dir),
        patch.object(logging_config, "LOG_FILE", log_dir / "ofac-agent.log"),
        patch.object(logging_config.logging.config, "dictConfig"),
    ):
        logging_config.configure_logging()

    assert log_dir.exists()
    assert log_dir.is_dir()


def test_configure_logging_calls_dict_config(tmp_path):
    log_dir = tmp_path / "logs"

    with (
        patch.object(logging_config, "LOG_DIR", log_dir),
        patch.object(logging_config, "LOG_FILE", log_dir / "ofac-agent.log"),
        patch.object(logging_config.logging.config, "dictConfig") as mock_dict_config,
    ):
        logging_config.configure_logging()

    mock_dict_config.assert_called_once()


def test_configure_logging_configures_console_and_file_handlers(tmp_path):
    log_dir = tmp_path / "logs"
    log_file = log_dir / "ofac-agent.log"

    with (
        patch.object(logging_config, "LOG_DIR", log_dir),
        patch.object(logging_config, "LOG_FILE", log_file),
        patch.object(logging_config.logging.config, "dictConfig") as mock_dict_config,
    ):
        logging_config.configure_logging()

    config = mock_dict_config.call_args.args[0]

    assert "console" in config["handlers"]
    assert "file" in config["handlers"]

    assert config["handlers"]["console"]["class"] == "logging.StreamHandler"
    assert config["handlers"]["file"]["class"] == (
        "logging.handlers.RotatingFileHandler"
    )


def test_configure_logging_sets_root_logger_level(tmp_path):
    log_dir = tmp_path / "logs"

    with (
        patch.object(logging_config, "LOG_DIR", log_dir),
        patch.object(logging_config, "LOG_FILE", log_dir / "ofac-agent.log"),
        patch.object(logging_config.logging.config, "dictConfig") as mock_dict_config,
    ):
        logging_config.configure_logging()

    config = mock_dict_config.call_args.args[0]

    assert config["root"]["level"] == "DEBUG"
    assert config["root"]["handlers"] == ["console", "file"]


def test_configure_logging_uses_expected_file_configuration(tmp_path):
    log_dir = tmp_path / "logs"
    log_file = log_dir / "ofac-agent.log"

    with (
        patch.object(logging_config, "LOG_DIR", log_dir),
        patch.object(logging_config, "LOG_FILE", log_file),
        patch.object(logging_config.logging.config, "dictConfig") as mock_dict_config,
    ):
        logging_config.configure_logging()

    file_handler = mock_dict_config.call_args.args[0]["handlers"]["file"]

    assert file_handler["filename"] == str(log_file)
    assert file_handler["maxBytes"] == 10 * 1024 * 1024
    assert file_handler["backupCount"] == 5
    assert file_handler["encoding"] == "utf-8"
    assert file_handler["level"] == "DEBUG"

def test_configure_logging_sets_handler_levels():
    with patch.object(logging_config.logging.config, "dictConfig") as mock_dict_config:
        logging_config.configure_logging()

    config = mock_dict_config.call_args.args[0]

    assert config["handlers"]["console"]["level"] == "INFO"
    assert config["handlers"]["file"]["level"] == "DEBUG"


def test_project_root_points_to_repository_root():
    assert logging_config.PROJECT_ROOT == (
        logging_config.Path(__file__).resolve().parents[3]
    )