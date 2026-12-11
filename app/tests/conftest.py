"""conftest.py: what every test may ask for.

The tests read the repository's own files: the registry in sources/, its
schema, the schemas in app/schemas, the recordings beside the tests. These
fixtures say where they are, so no test builds a path of its own. One more
fixture, used by every test without asking, refuses any connection.
"""

import socket
from pathlib import Path

import pytest

from agents.sources.outlines import Outlines, load_outlines
from agents.sources.registry import Registry, load_registry
from support import Checker


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test calls a source (ADR 0022). A test that opens a connection
    fails, and says where to."""

    def refuse(self: socket.socket, address: object) -> None:
        raise AssertionError(f"a test opened a connection to {address!r}")

    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.fixture(scope="session")
def repository() -> Path:
    """The root of the repository."""
    root = Path(__file__).resolve().parents[2]
    assert (root / "CLAUDE.md").is_file(), f"{root} is not the repository root"
    return root


@pytest.fixture(scope="session")
def source_schema(repository: Path) -> Path:
    return repository / "schema" / "source.schema.json"


@pytest.fixture(scope="session")
def registry(repository: Path, source_schema: Path) -> Registry:
    """The registry as committed."""
    return load_registry(repository / "sources", source_schema)


@pytest.fixture(scope="session")
def outlines(repository: Path) -> Outlines:
    """The outlines of the countries and of the Weather Service's zones, and
    the code lists that name them, as committed (ADR 0021, 0043)."""
    shapes = repository / "sources" / "shapes"
    files = ("countries", "nws-forecast-zones", "nws-fire-zones", "nws-counties")
    return load_outlines([shapes / f"{name}.geojson" for name in files], {"gov-uk-names": shapes / "gov-uk-names.yaml"})


@pytest.fixture(scope="session")
def recordings(repository: Path) -> Path:
    """Where the recorded responses are (ADR 0022)."""
    return repository / "app" / "tests" / "recordings"


@pytest.fixture(scope="session")
def fixtures(repository: Path) -> Path:
    """Where the responses written by hand are: the same two files as a
    recording, for a source whose licence does not allow one (ADR 0022)."""
    return repository / "app" / "tests" / "fixtures"


@pytest.fixture(scope="session")
def checker(repository: Path) -> Checker:
    """Checks a document against one of the app's schemas."""
    return Checker(repository)
