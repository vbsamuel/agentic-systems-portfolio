"""Scoped native causal instrumentation for actual tool and model calls.

No input bodies, authorization headers, tokens, secrets or full URLs are
persisted. Every child span belongs to the invoking recorded stage.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from .event_journal import EventJournal

_active: ContextVar[tuple[EventJournal, str, str | None] | None] = ContextVar(
    "agentic_active_span", default=None
)


@contextmanager
def stage_scope(
    journal: EventJournal, run_id: str, parent_id: str | None
) -> Iterator[None]:
    """Bind nested tool events to this stage and restore the prior scope on exit."""
    token = _active.set((journal, run_id, parent_id))
    try:
        yield
    finally:
        _active.reset(token)


def emit(
    kind: str, payload: dict[str, Any], parent_id: str | None = None
) -> str | None:
    """Append a child event and return its ID, or None outside a stage scope."""
    active = _active.get()
    if active is None:
        return None
    journal, run_id, stage_parent = active
    return journal.append(run_id, kind, payload, parent_id=parent_id or stage_parent)[
        "event_id"
    ]
