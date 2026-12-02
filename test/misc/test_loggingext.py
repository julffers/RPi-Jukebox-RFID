import logging
import logging.handlers

import misc.loggingext as loggingext


LOGGER_CONFIG = """
version: 1
handlers:
  console:
    class: logging.StreamHandler
    level: DEBUG
    stream: ext://sys.stdout
  file:
    class: logging.handlers.RotatingFileHandler
    level: DEBUG
    filename: {logfile}
loggers:
  jb:
    level: DEBUG
    handlers: [console, file]
    propagate: false
"""


def _configure(tmp_path):
    config = tmp_path / 'logger.yaml'
    config.write_text(LOGGER_CONFIG.format(logfile=tmp_path / 'app.log'))
    logger = loggingext.configure_from_file(str(config))
    levels = {type(h): h.level for h in logger.handlers}
    for h in list(logger.handlers):
        h.close()
        logger.removeHandler(h)
    return levels


def test_console_keeps_configured_level_outside_systemd(tmp_path, monkeypatch):
    monkeypatch.delenv('INVOCATION_ID', raising=False)

    levels = _configure(tmp_path)

    assert levels[logging.StreamHandler] == logging.DEBUG
    assert levels[logging.handlers.RotatingFileHandler] == logging.DEBUG


def test_console_is_limited_to_warnings_as_service(tmp_path, monkeypatch):
    monkeypatch.setenv('INVOCATION_ID', 'abc123')

    levels = _configure(tmp_path)

    assert levels[logging.StreamHandler] == logging.WARNING
    # The log file keeps the full detail
    assert levels[logging.handlers.RotatingFileHandler] == logging.DEBUG
