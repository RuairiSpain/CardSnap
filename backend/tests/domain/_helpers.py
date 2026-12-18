"""Tiny helpers so domain tests run both under pytest and tools/run_domain_tests.py."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def raises(exc_type: type[BaseException], func: Callable[..., Any], *args: Any, **kwargs: Any) -> BaseException:
    try:
        func(*args, **kwargs)
    except exc_type as exc:
        return exc
    raise AssertionError(f"{exc_type.__name__} not raised")
