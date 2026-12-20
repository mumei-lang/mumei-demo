"""Instrumented serial line reader over an in-memory stream."""
from __future__ import annotations

from dataclasses import dataclass
from io import StringIO


@dataclass(frozen=True)
class Event:
    kind: str
    request_id: int | None = None
    value: str | None = None


@dataclass(frozen=True)
class Trace:
    events: tuple[Event, ...]
    termination: str
    capture_complete: bool = True


def read_all_lines(lines: list[str], fail_after: int | None) -> Trace:
    events = []
    with StringIO("".join(line + "\n" for line in lines), newline="\n") as stream:
        for request_id in range(1, len(lines) + 2):
            events.append(Event("request", request_id))
            if fail_after == request_id - 1:
                return Trace(tuple(events), "modeled_read_failure")
            line = stream.readline()
            events.append(Event("buffer_update"))
            if not line:
                events.append(Event("eof", request_id))
                return Trace(tuple(events), "normal")
            events.append(Event("line", request_id, line.removesuffix("\n")))
    raise RuntimeError("reader did not reach EOF within the fixture bound")
