"""conftest.py: what every test may ask for.

The tests read the repository's own files: the registry in sources/, its
schema, the schemas in app/schemas, the recordings beside the tests. These
fixtures say where they are, so no test builds a path of its own. One more
fixture, used by every test without asking, refuses any connection, except
to the OPA the tests start on this machine.

The policy tests ask the bundle the Policy step of scripts/check.sh built,
named by GONOGO_POLICY_BUILT. Run by hand, without it, the bundle is built
here, with the pinned OPA, which scripts/get-policy-tools.sh fetches.
"""

import os
import socket
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from agents.policy.local import LocalOPA, free_port
from agents.sources.outlines import Outlines, load_outlines
from agents.sources.registry import Registry, load_registry
from support import Built, Checker, RunningOPA

# The loopback addresses of the OPA servers the tests started. Only these
# may be connected to.
OPA_ADDRESSES: set[tuple[str, int]] = set()

_CONNECT = socket.socket.connect


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test calls a source (ADR 0022). A test that opens a connection
    fails, and says where to. The OPA a test started is on this machine,
    and may be asked."""

    def refuse(self: socket.socket, address: object) -> None:
        if address in OPA_ADDRESSES:
            _CONNECT(self, address)
            return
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
    files = ("countries", "nws-forecast-zones", "nws-fire-zones", "nws-counties", "nps-parks")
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


@pytest.fixture(scope="session")
def opa_binary(repository: Path) -> Path:
    """The pinned OPA (platform/versions.yaml)."""
    binary = repository / ".tools" / "bin" / "opa"
    if not binary.is_file():
        pytest.fail(f"{binary} is missing: run scripts/get-policy-tools.sh")
    return binary


@pytest.fixture(scope="session")
def built_policy(repository: Path, opa_binary: Path, tmp_path_factory: pytest.TempPathFactory) -> Built:
    """The bundle scripts/check.sh built, or one built here."""
    named = os.environ.get("GONOGO_POLICY_BUILT")
    where = Path(named) if named else tmp_path_factory.mktemp("policy")
    if not named:
        # The script and its arguments are the repository's own.
        subprocess.run(  # noqa: S603
            [str(repository / "scripts" / "build-policy.sh"), str(where)],
            check=True,
            capture_output=True,
            cwd=repository,
        )
    return Built(bundle=where / "bundle.tar.gz", digest=(where / "digest").read_text(encoding="utf-8").strip())


@pytest.fixture(scope="session")
def decision_schemas(repository: Path) -> Path:
    """What each decision point is asked and answers (policy/schemas)."""
    return repository / "policy" / "schemas" / "decisions"


@pytest.fixture(scope="session")
def start_opa(repository: Path, opa_binary: Path, built_policy: Built) -> Callable[[Path], LocalOPA]:
    """Starts an OPA on this machine, with the built bundle and
    policy/system, that the tests may connect to. Its log goes to the path
    given. The caller stops it."""

    def start(log: Path) -> LocalOPA:
        port = free_port()
        OPA_ADDRESSES.add(("127.0.0.1", port))
        server = LocalOPA(opa_binary, built_policy.bundle, repository / "policy" / "system", log=log, port=port)
        server.start()
        return server

    return start


@pytest.fixture(scope="session")
def opa(
    built_policy: Built, start_opa: Callable[[Path], LocalOPA], tmp_path_factory: pytest.TempPathFactory
) -> Iterator[RunningOPA]:
    """One OPA for the session's tests."""
    log = tmp_path_factory.mktemp("opa") / "decisions.log"
    server = start_opa(log)
    yield RunningOPA(address=server.address, digest=built_policy.digest, log=log)
    server.stop()
