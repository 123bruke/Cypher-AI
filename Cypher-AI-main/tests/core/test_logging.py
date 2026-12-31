"""Unit tests for logging configuration."""
import logging

from backend.core.logging import RequestIdFilter, get_logger, setup_logging
from backend.core.request_context import reset_request_id, set_request_id


def test_request_id_filter_sets_record_request_id():
    token = set_request_id("req-42")
    try:
        record = logging.LogRecord(
            name="x", level=logging.INFO, pathname=__file__, lineno=1,
            msg="hi", args=(), exc_info=None,
        )
        assert RequestIdFilter().filter(record) is True
        assert record.request_id == "req-42"
    finally:
        reset_request_id(token)


def test_setup_logging_configures_root_handler():
    setup_logging(log_level_override="DEBUG")
    root = logging.getLogger()
    assert root.handlers
    assert root.level == logging.DEBUG
    assert isinstance(root.handlers[0].filters[0], RequestIdFilter)


def test_get_logger_returns_named_logger():
    logger = get_logger("backend.test")
    assert logger.name == "backend.test"
    assert isinstance(logger, logging.Logger)


def test_setup_logging_sets_third_party_levels():
    setup_logging(log_level_override="INFO")
    assert logging.getLogger("uvicorn").level == logging.WARNING
    setup_logging(log_level_override="DEBUG")
    assert logging.getLogger("uvicorn").level == logging.DEBUG
