"""Execute CLI entry points with a fresh module and restore imported test fixtures."""

import runpy
import sys


def run_cli_module(name: str) -> None:
    """Give runpy an unloaded target while retaining the caller's module identity."""
    previous = sys.modules.pop(name, None)
    try:
        runpy.run_module(name, run_name="__main__")
    finally:
        if previous is not None:
            sys.modules[name] = previous
