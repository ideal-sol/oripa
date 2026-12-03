"""Private per-session timings; the measurement vocabulary contains no command arguments."""
import contextlib
import contextvars
import json
import os
import time

directory = contextvars.ContextVar("old_test_timing_directory", default=None)
cached_only = contextvars.ContextVar("old_test_cached_evidence", default=False)


@contextlib.contextmanager
def session(folder, *, require_cache=False):
    location = directory.set(folder)
    mode = cached_only.set(require_cache)
    try:
        yield
    finally:
        cached_only.reset(mode)
        directory.reset(location)


@contextlib.contextmanager
def measure(operation, detail=""):
    start = time.time_ns()
    clock = time.monotonic_ns()
    result = {"operation": operation, "detail": detail, "start_ns": start}
    try:
        yield result
    finally:
        result.update(end_ns=time.time_ns(), duration_ns=time.monotonic_ns() - clock)
        record(result)


def record(result):
    folder = directory.get()
    if folder is not None:
        line = (json.dumps(result, sort_keys=True) + "\n").encode()
        fd = os.open(folder / "timings.jsonl", os.O_CREAT | os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
