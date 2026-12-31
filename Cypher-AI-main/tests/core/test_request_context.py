"""Unit tests for request id context helpers."""
import re

import pytest

from backend.core import request_context as rc


def test_new_request_id_is_hex_uuid():
    value = rc.new_request_id()
    assert re.fullmatch(r"[0-9a-f]{32}", value)


def test_clean_request_id_accepts_safe_values():
    assert rc.clean_request_id("abc-1.2_X") == "abc-1.2_X"
    assert rc.clean_request_id("good-id_1.2") == "good-id_1.2"


@pytest.mark.parametrize("value", [None, "", "bad id", "too long " * 2, "a" * 65])
def test_clean_request_id_rejects_unsafe_values(value):
    assert rc.clean_request_id(value) is None


def test_context_get_default_and_set_reset():
    token = rc.set_request_id("req-1")
    try:
        assert rc.get_request_id() == "req-1"
    finally:
        rc.reset_request_id(token)
    assert rc.get_request_id() == "-"


def test_context_var_isolation_between_sets():
    token1 = rc.set_request_id("one")
    token2 = rc.set_request_id("two")
    assert rc.get_request_id() == "two"
    rc.reset_request_id(token2)
    assert rc.get_request_id() == "one"
    rc.reset_request_id(token1)
    assert rc.get_request_id() == "-"
