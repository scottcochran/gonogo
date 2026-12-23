"""local.py: the router on this machine (ADR 0024, 0044).

It runs the same program a cluster runs, from the pyvalhalla package, on the
data scripts/build-routes.sh wrote for one state. It listens on the loopback
address only, and is stopped when the block ends. Use it as
`with LocalRouter(folder) as local`, then ask through client.Router at
`local.address`, with `local.data_date`.

The package is in the dependency group "router", which a run needs and the
tests do not: they answer from recordings.

The folder holds:

  tiles.tar       the roads, as one file
  valhalla.json   the router's own settings, as its package writes them. The
                  address, the data file and the log are set here at start
  routes.json     the state, where the data came from, and its date
"""

import datetime
import importlib.util
import json
import subprocess
import tempfile
import time
from pathlib import Path
from types import TracebackType
from typing import Any, Self

import httpx

from agents.policy.local import free_port

START_SECONDS = 15.0
THREADS = "2"


def program() -> Path:
    """The router in the installed package. The package is not imported:
    only its program is run."""
    found = importlib.util.find_spec("valhalla")
    folders = list(found.submodule_search_locations or []) if found else []
    for folder in folders:
        path = Path(folder) / "bin" / "valhalla_service"
        if path.is_file():
            return path
    raise FileNotFoundError("the router is not installed: run with `uv run --group router`")


class LocalRouter:
    """Runs the router on the data in one folder."""

    def __init__(self, folder: Path, *, service: Path | None = None) -> None:
        for name in ("tiles.tar", "valhalla.json", "routes.json"):
            if not (folder / name).is_file():
                raise FileNotFoundError(f"{folder / name} is missing: run scripts/build-routes.sh")
        about = json.loads((folder / "routes.json").read_text(encoding="utf-8"))
        self.state: str = about["state"]
        self.data_date = datetime.date.fromisoformat(about["data_date"])
        # The state's name, as Geofabrik writes it, for a user to read.
        self.covers = self.state.replace("-", " ").title()
        self.address = ""
        self._folder = folder
        self._service = service or program()
        self._process: subprocess.Popen[bytes] | None = None
        self._settings: tempfile.TemporaryDirectory[str] | None = None

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self.stop()

    def settings(self, port: int) -> dict[str, Any]:
        """The package's settings, with this machine's address and data.
        Nothing is logged: a log could hold the places asked about."""
        settings: dict[str, Any] = json.loads((self._folder / "valhalla.json").read_text(encoding="utf-8"))
        settings["httpd"]["service"]["listen"] = f"tcp://127.0.0.1:{port}"
        settings["mjolnir"]["tile_extract"] = str(self._folder / "tiles.tar")
        settings["mjolnir"]["tile_dir"] = ""
        settings["logging"] = {"type": ""}
        return settings

    def start(self) -> str:
        """Start the router, wait until it answers, and return its address."""
        port = free_port()
        self._settings = tempfile.TemporaryDirectory(prefix="gonogo-router-")
        path = Path(self._settings.name) / "valhalla.json"
        path.write_text(json.dumps(self.settings(port)), encoding="utf-8")
        # Built here from paths the caller gave, never from a request, and
        # run without a shell.
        self._process = subprocess.Popen(  # noqa: S603
            [str(self._service), "--inproc-sockets", str(path), THREADS],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.address = f"http://127.0.0.1:{port}"
        try:
            self._wait(self._process)
        except BaseException:
            # Whatever went wrong, no router is left running behind it.
            self.stop()
            raise
        return self.address

    def _wait(self, process: subprocess.Popen[bytes]) -> None:
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"the router stopped as it started, with status {process.returncode}")
            try:
                if httpx.get(f"{self.address}/status", timeout=1.0).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.05)
        raise RuntimeError(f"the router did not answer within {START_SECONDS} seconds")

    def stop(self) -> None:
        """Stop the router, if it is running."""
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
            self._process = None
        if self._settings is not None:
            self._settings.cleanup()
            self._settings = None
