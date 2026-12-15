"""Runs one headless session as a child process, bounded in time, saving its transcript as it arrives."""

import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

# An interrupt lets the CLI end its turn and write the final result message with the
# run's cost; a session that ignores it is killed after the grace period.
INTERRUPT_GRACE_SECONDS: float = 20.0


@dataclass(frozen=True)
class ProcessOutcome:
    exit_code: int
    timed_out: bool
    stopped_by_observer: bool
    duration_seconds: float


def run_headless(
    command: Sequence[str],
    environment: Mapping[str, str],
    working_dir: Path,
    transcript_file: Path,
    stderr_file: Path,
    timeout_seconds: float,
    should_stop: Callable[[str], bool] | None = None,
    interrupt_grace_seconds: float = INTERRUPT_GRACE_SECONDS,
) -> ProcessOutcome:
    """Run the session to its end, to the timeout, or until `should_stop` says a line settles the question."""
    started_at: float = time.monotonic()
    timed_out: threading.Event = threading.Event()
    stopped_by_observer: bool = False
    with transcript_file.open("w", encoding="utf-8") as transcript, stderr_file.open("w", encoding="utf-8") as stderr:
        process: subprocess.Popen[str] = subprocess.Popen(
            list(command), cwd=working_dir, env=dict(environment), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=stderr, text=True, encoding="utf-8", errors="replace",
            start_new_session=True,
        )
        stopper: _GroupStopper = _GroupStopper(process, interrupt_grace_seconds)

        def stop_at_timeout() -> None:
            timed_out.set()
            stopper.stop()

        timeout_timer: threading.Timer = threading.Timer(timeout_seconds, stop_at_timeout)
        timeout_timer.start()
        try:
            assert process.stdout is not None
            for line in process.stdout:
                transcript.write(line)
                transcript.flush()
                if should_stop is not None and not stopped_by_observer and should_stop(line):
                    stopped_by_observer = True
                    stopper.stop()
            exit_code: int = process.wait()
        finally:
            timeout_timer.cancel()
            stopper.finish()
            if process.stdout is not None:
                process.stdout.close()
    return ProcessOutcome(
        exit_code=exit_code,
        timed_out=timed_out.is_set(),
        stopped_by_observer=stopped_by_observer,
        duration_seconds=time.monotonic() - started_at,
    )


class _GroupStopper:
    """Stops the session and everything it started: interrupt first, kill if it lingers."""

    def __init__(self, process: subprocess.Popen[str], grace_seconds: float) -> None:
        self._process: subprocess.Popen[str] = process
        self._kill_timer: threading.Timer = threading.Timer(grace_seconds, self._signal_group, [signal.SIGKILL])
        self._lock: threading.Lock = threading.Lock()
        self._stopping: bool = False

    def stop(self) -> None:
        with self._lock:
            if self._stopping:
                return
            self._stopping = True
        self._signal_group(signal.SIGINT)
        self._kill_timer.start()

    def finish(self) -> None:
        """Leave nothing behind: a session that exited may still have children running."""
        self._kill_timer.cancel()
        self._signal_group(signal.SIGKILL)

    def _signal_group(self, signal_number: int) -> None:
        try:
            os.killpg(self._process.pid, signal_number)
        except ProcessLookupError:
            pass
