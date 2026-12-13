"""local.py: OPA on this machine, as the sidecar runs in a pod (ADR 0026, 0044).

The tests and a local run ask the same OPA a pod would: the pinned binary,
the built bundle, and the system bundle in policy/system that erases the
input from the decision log and keeps the interface read-only. It listens
on the loopback address only.

The decision log goes where the caller says: a file, added to, or nowhere. Each entry
holds the decision id, the path, the result and the policy digest, and never
the input (ADR 0039).

OPA is started as a separate process and stopped when the block ends. Use it
as `with LocalOPA(...) as address`.
"""

import socket
import subprocess
import time
from pathlib import Path
from types import TracebackType
from typing import IO, Self

import httpx

# How long OPA has to load the bundle and say it is healthy.
START_SECONDS = 15.0


class LocalOPA:
    """Runs OPA with the built bundle and the system bundle."""

    def __init__(
        self, opa: Path, bundle: Path, system: Path, *, log: Path | None = None, port: int | None = None
    ) -> None:
        for path in (opa, bundle, system):
            if not path.exists():
                raise FileNotFoundError(f"{path} is missing")
        self._opa = opa
        self._bundle = bundle
        self._system = system
        self._log_path = log
        self._log: IO[bytes] | None = None
        self._port = port
        self._process: subprocess.Popen[bytes] | None = None
        self.address = ""

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self.stop()

    def start(self) -> str:
        """Start OPA, wait until it is healthy, and return its address."""
        port = self._port or free_port()
        command = [
            str(self._opa),
            "run",
            "--server",
            "--addr",
            f"127.0.0.1:{port}",
            "--authorization",
            "basic",
            "--set",
            "decision_logs.console=true",
            "--log-level",
            "error",
            "--bundle",
            str(self._bundle),
            str(self._system),
        ]
        if self._log_path is not None:
            self._log = self._log_path.open("ab")
        # The command is built here from paths the caller gave, never from a
        # request, and runs without a shell.
        self._process = subprocess.Popen(  # noqa: S603
            command, stdout=self._log or subprocess.DEVNULL, stderr=self._log or subprocess.DEVNULL
        )
        self.address = f"http://127.0.0.1:{port}"
        try:
            self._wait(self._process)
        except BaseException:
            # Whatever went wrong, no OPA is left running behind it.
            self.stop()
            raise
        return self.address

    def _wait(self, process: subprocess.Popen[bytes]) -> None:
        """Wait until OPA says it is healthy."""
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"OPA stopped as it started, with status {process.returncode}")
            try:
                if httpx.get(f"{self.address}/health", timeout=1.0).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.05)
        raise RuntimeError(f"OPA was not healthy within {START_SECONDS} seconds")

    def stop(self) -> None:
        """Stop OPA, if it is running."""
        if self._process is None:
            return
        self._process.terminate()
        try:
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._process = None
        if self._log is not None:
            self._log.close()
            self._log = None


def free_port() -> int:
    """A port on the loopback address that nothing holds now."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port
