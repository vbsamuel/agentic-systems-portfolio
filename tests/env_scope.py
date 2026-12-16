"""Isolate test settings without clearing unrelated Windows process variables."""

import os
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def temporary_env(values: dict[str, str]) -> Iterator[None]:
    """Restore only the environment keys changed by this test."""
    previous = {key: os.getenv(key) for key in values}
    try:
        os.environ.update(values)
        yield
    finally:
        for key, original in previous.items():
            if original is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = original
